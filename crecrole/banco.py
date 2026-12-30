"""Historias guardadas em pastas: um historia.json legivel e os arquivos de cada uma."""
import copy
import re
import secrets
import shutil
import threading
import time

from . import equalizador, midia, roteiro
from .config import HISTORIAS, TELAS
from .ferramentas import Erro, NaoAchei, gravar_json, ler_json
from .movimento import CAMERAS, MOVIMENTOS

trava = threading.RLock()
RE_ID = re.compile(r"[a-z0-9]{6,24}")
TIPOS = ("", "clipe", "poses", "camadas", "imagem")
AJUSTES = {"camera": "auto", "foco": [0.5, 0.5], "mov": "respira", "tam": 0.6, "x": 0.5, "y": 0.86, "espelhar": False,
           "sombra": True, "repetir": 0, "inicio": 0.0, "som_clipe": False}
VOZ_PADRAO = {"modo": "narrador", "narrador": {"voz": "local:alex", "vel": 0, "tom": 0},
              "personagens": {}, "pronuncias": {}, "nao_personagens": []}
LEGENDA_PADRAO = {"ligada": True, "cor": "amarelo", "posicao": "meio", "maiusculas": False}
MUSICA_PADRAO = {"arq": None, "volume": 0.5}
LUGAR_DA_LEGENDA = {"vertical": "meio", "horizontal": "baixo"}      # em pe, os botoes das redes cobrem embaixo; deitada, o meio cobre a imagem


def pasta(hid):
    if not RE_ID.fullmatch(hid or ""):
        raise NaoAchei("História não encontrada.")
    return HISTORIAS / hid


def ler(hid):
    h = ler_json(pasta(hid) / "historia.json")
    if not h:
        raise NaoAchei("História não encontrada.")
    return h


def salvar(h, mudou=True):
    """mudou = a alteracao muda o video (o que ja foi gerado fica marcado como antigo)."""
    h["mudada"] = round(time.time(), 3)            # com milesimos: duas historias no mesmo segundo nao trocam de lugar
    if mudou:
        h["rev"] = h.get("rev", 0) + 1
    gravar_json(pasta(h["id"]) / "historia.json", h)
    return h


def listar(dono):
    """As historias de uma pessoa, da mais recente para a mais antiga."""
    hs = [ler_json(p) for p in HISTORIAS.glob("*/historia.json")]
    return sorted((h for h in hs if h and h.get("dono") == dono), key=lambda h: -h.get("mudada", 0))


def adotar(dono):
    """As historias de antes dos usuarios passam a ser do administrador."""
    with trava:
        for h in listar(None):
            gravar_json(pasta(h["id"]) / "historia.json", {**h, "dono": dono})


def ocupa(dono):
    """(quantas historias, MB no disco)"""
    hs = listar(dono)
    return len(hs), round(sum(p.stat().st_size for h in hs for p in pasta(h["id"]).rglob("*") if p.is_file()) / 1e6, 1)


def tela_de(h):
    """vertical ou horizontal. As historias de antes da 1.7.0 nao tem o campo."""
    return h.get("tela", "vertical")


def mudar_tela(h, tela):
    """A legenda vai junto para o lugar certo da tela nova."""
    if tela not in TELAS:
        raise Erro("Formato de tela desconhecido.")
    if tela != tela_de(h):
        h["tela"], h["legenda"]["posicao"] = tela, LUGAR_DA_LEGENDA[tela]


def nova(titulo, dono, tela="vertical"):
    """Historia nova ja nasce com as vozes, os personagens e a legenda da ultima que a pessoa mexeu."""
    with trava:
        antes = next(iter(listar(dono)), {})
        h = {"id": time.strftime("%y%m%d") + secrets.token_hex(4), "dono": dono, "titulo": limpar_titulo(titulo), "criada": int(time.time()),
             "rev": 0, "cor": (antes.get("cor", 3) + 1) % 4, "roteiro": "", "cenas": [], "guardadas": [],
             "voz": copy.deepcopy(antes.get("voz") or VOZ_PADRAO), "legenda": dict(antes.get("legenda") or LEGENDA_PADRAO),
             "musica": dict(MUSICA_PADRAO, volume=(antes.get("musica") or MUSICA_PADRAO)["volume"]), "saidas": {}, "tela": tela_de(antes)}
        mudar_tela(h, tela)
        return salvar(h)


def limpar_titulo(t):
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(t or ""))).strip()[:80] or "Sem título"


def apagar(hid):
    with trava:
        ler(hid)
        shutil.rmtree(pasta(hid))


def nova_cena(c):
    return {"id": secrets.token_hex(4), "chave": c["chave"], "texto": c["texto"], "tipo": "", "imagens": [], "personagens": [],
            "fundo": None, "clipe": None, "gravacao": None, "ajustes": copy.deepcopy(AJUSTES)}


def tem_midia(c):
    return bool(c["imagens"] or c["personagens"] or c["fundo"] or c["clipe"] or c["gravacao"])


def ler_roteiro(h, texto=None):
    v = h["voz"]
    return roteiro.analisar(h["roteiro"] if texto is None else texto, v["personagens"], v["nao_personagens"])


def trocar_roteiro(h, texto):
    """Guarda o texto novo sem perder as imagens: cada cena continua com as suas, mesmo se mudar de lugar."""
    if texto != h["roteiro"]:
        h["texto_rev"] = h.get("texto_rev", 0) + 1       # conta so as mudancas do texto: e o que diz se outro aparelho escreveu
    h["roteiro"] = texto
    novas = ler_roteiro(h)["cenas"]
    antigas = h["cenas"] + h["guardadas"]
    atuais = len(h["cenas"])
    par = roteiro.casar([c["chave"] for c in h["cenas"]], [c["chave"] for c in novas])
    guardadas = {c["chave"]: atuais + i for i, c in enumerate(h["guardadas"])}
    cenas, usadas = [], set()
    for c, i in zip(novas, par):
        if i is None or (antigas[i]["chave"] != c["chave"] and c["chave"] in guardadas):
            i = guardadas.pop(c["chave"], i)              # linha que voltou: recupera as imagens que ela tinha
        velha = antigas[i] if i is not None and i not in usadas else None
        if velha:
            usadas.add(i)
        cenas.append({**velha, "chave": c["chave"], "texto": c["texto"]} if velha else nova_cena(c))
    sobras = [c for i, c in enumerate(antigas) if i not in usadas and tem_midia(c)]
    sobras.sort(key=lambda c: c in h["guardadas"])
    for c in sobras[40:]:
        for f in fichas(c):
            midia.apagar(pasta(h["id"]) / "midia", f["arq"])
    h["cenas"], h["guardadas"] = cenas, sobras[:40]
    return h


def fichas(c):
    return [f for f in (*c["imagens"], *c["personagens"], c["fundo"], c["clipe"], c["gravacao"]) if f]


def cena(h, cid):
    for c in h["cenas"]:
        if c["id"] == cid:
            return c
    raise NaoAchei("Essa cena não existe mais. Atualize a página.")


def tipo_de(c):
    """Tipo escolhido, ou o que da para deduzir do que ja foi enviado."""
    if c["tipo"]:
        return c["tipo"]
    if c["clipe"]:
        return "clipe"
    if c["personagens"] or c["fundo"]:
        return "camadas"
    return "poses" if len(c["imagens"]) > 1 else "imagem" if c["imagens"] else ""


def falta(c):
    """O que ainda falta para a cena entrar no video final (texto curto) ou None."""
    t = tipo_de(c)
    if t == "clipe":
        return None if c["clipe"] else "falta o clipe"
    if t == "camadas":
        return ("falta o fundo e o personagem" if not c["fundo"] and not c["personagens"] else
                "falta o personagem" if not c["personagens"] else "falta o fundo" if not c["fundo"] else None)
    if t == "poses" and len(c["imagens"]) == 1:
        return "falta a segunda pose"
    return None if c["imagens"] else "sem imagem"


def ajustar_cena(c, dados):
    """Aplica so campos conhecidos, com limites."""
    if "tipo" in dados:
        if dados["tipo"] not in TIPOS:
            raise Erro("Tipo de cena desconhecido.")
        c["tipo"] = dados["tipo"]
    a = c["ajustes"]
    d = dados.get("ajustes") or {}
    if d.get("camera") in CAMERAS:
        a["camera"] = d["camera"]
    if d.get("mov") in MOVIMENTOS:
        a["mov"] = d["mov"]
    for campo, menor, maior in (("tam", 0.1, 1.8), ("x", -0.3, 1.3), ("y", 0.1, 1.6), ("inicio", 0, 600), ("repetir", 0, 12)):
        if campo in d:
            a[campo] = round(min(maior, max(menor, _num(d[campo]))), 4)
    if "foco" in d and isinstance(d["foco"], list) and len(d["foco"]) == 2:
        a["foco"] = [round(min(1.0, max(0.0, _num(v))), 4) for v in d["foco"]]
    for campo in ("espelhar", "sombra", "som_clipe"):
        if campo in d:
            a[campo] = bool(d[campo])
    for lista in ("imagens", "personagens"):               # nova ordem das poses
        ordem = dados.get("ordem_" + lista)
        if ordem and sorted(ordem) == sorted(f["arq"] for f in c[lista]):
            c[lista].sort(key=lambda f: ordem.index(f["arq"]))


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise Erro("Valor inválido.") from None
    if v != v or abs(v) == float("inf"):
        raise Erro("Valor inválido.")
    return v


def ajustar_voz(h, d):
    v = h["voz"]
    if "modo" in d:
        if d["modo"] not in ("narrador", "personagens", "gravacao"):
            raise Erro("Modo de voz desconhecido.")
        v["modo"] = d["modo"]
    if "narrador" in d:
        v["narrador"] = _voz(d["narrador"])
    if "personagens" in d:
        limpos = {}
        for nome, x in list(d["personagens"].items())[:40]:
            nome = re.sub(r"\s+", " ", str(nome)).strip()
            if not re.fullmatch(r"[^:\[\]\"\u201c\u201d.!?,;]{1,40}", nome):
                raise Erro(f"“{nome[:40]}” não serve como nome de personagem: use só letras, números e espaços.")
            limpos[nome] = _voz(x)
        v["personagens"] = limpos
    if "pronuncias" in d:
        v["pronuncias"] = {str(k).strip()[:40]: str(x).strip()[:80] for k, x in list(d["pronuncias"].items())[:80]
                           if str(k).strip() and str(x).strip()}
    if "nao_personagens" in d:
        v["nao_personagens"] = [str(x).strip()[:40] for x in d["nao_personagens"]][:80]
    if "personagens" in d or "nao_personagens" in d:       # muda como as linhas "Nome: ..." sao lidas
        trocar_roteiro(h, h["roteiro"])


def _voz(x):
    if not re.fullmatch(r"(edge:[A-Za-z]{2,3}(-[A-Za-z0-9]+){2,4}|local:[a-z]+)", str(x.get("voz", ""))):
        raise Erro("Voz desconhecida.")
    eq = equalizador.limpar(x.get("eq"))
    return {"voz": x["voz"], "vel": int(min(50, max(-50, _num(x.get("vel", 0))))), "tom": int(min(5, max(-5, _num(x.get("tom", 0))))),
            **({"eq": eq} if eq else {})}

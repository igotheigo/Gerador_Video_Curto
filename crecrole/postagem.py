"""Postagens com data: o que foi agendado, em que pe esta em cada rede e o caminho ate o Buffer.

Cada historia guarda as suas em envios.json, e uma copia do video em envios/<id>.mp4: mudar a historia depois nao muda o que vai ao ar.
Estados de cada rede: espera, enviando, agendado, postado, erro, incerto (nao sei se o Buffer recebeu), cancelado; no Kwai, mao e postado.
"""
import fcntl
import os
import re
import secrets
import shutil
import sys
import time
from contextlib import contextmanager

from . import banco, buffer, contas
from .config import CONTAS, HISTORIAS
from .ferramentas import Conflito, Erro, NaoAchei, avisar, gravar_json, ler_json

ATIVOS = ("espera", "enviando", "agendado", "incerto")
FOLGA = 600                                      # o video precisa de tempo para subir
MAX_HASHTAGS = 5                                 # limite do TikTok pelo Buffer
LIMITES = {"tiktok": 2200, "instagram": 2200, "youtube": 5000, "facebook": 5000}
MAX_TITULO = 100                                 # YouTube
MAX_SHORT = 180                                  # segundos: acima disso o Buffer so manda lembrete
RE_HASHTAG = re.compile(r"(?<![\w#&])#(\w+)")


# ---------------------------------------------------------------- a ligacao com o Buffer (uma so, do administrador)

def _conf():
    return ler_json(CONTAS / "redes.json") or {}


def _guardar_conf(c):
    gravar_json(CONTAS / "redes.json", c, 0o600)


def _chave():
    k = _conf().get("chave")
    if not k:
        raise Erro("O Buffer não está ligado. O administrador liga em Conta, Redes sociais.")
    return k


def ligar(chave):
    chave = str(chave or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{16,4000}", chave):
        raise Erro("Isso não parece uma chave do Buffer. Copie de novo, inteira e sem espaços.")
    _guardar_conf(_com_canais({"chave": chave, "escolha": _conf().get("escolha") or {}}))


def _com_canais(c):
    canais = buffer.canais(c["chave"])
    escolha = {}
    for rede in buffer.REDES:
        meus = [x for x in canais if x["rede"] == rede]
        antes = c["escolha"].get(rede)
        escolha[rede] = antes if antes in [x["id"] for x in meus] else next((x["id"] for x in sorted(meus, key=lambda x: bool(x["problema"]))), None)
    return {**c, "canais": canais, "escolha": escolha, "visto": int(time.time())}


def atualizar():
    _guardar_conf(_com_canais({**_conf(), "chave": _chave()}))


def escolher(rede, canal):
    c = _conf()
    if canal not in [x["id"] for x in c.get("canais", []) if x["rede"] == rede]:
        raise Erro("Essa conta não está mais ligada no Buffer.")
    c["escolha"][rede] = canal
    _guardar_conf(c)


def desligar():
    (CONTAS / "redes.json").unlink(missing_ok=True)


def redes():
    """O que a tela recebe. A chave nunca sai daqui. O Facebook so aparece se houver uma Pagina ligada."""
    c = _conf()
    if c.get("chave") and set(buffer.REDES) - set(c.get("escolha") or {}):     # ligado numa versao que conhecia menos redes: pergunta de novo
        try:
            atualizar()
            c = _conf()
        except Erro:
            pass
    return {"ligado": bool(c.get("chave")), "visto": c.get("visto"), "redes": [
        {"rede": r, "nome": nome, "canal": (c.get("escolha") or {}).get(r),
         "canais": [{k: x[k] for k in ("id", "nome", "problema")} for x in c.get("canais", []) if x["rede"] == r]} for r, nome in buffer.REDES.items()
        if r != "facebook" or any(x["rede"] == r for x in c.get("canais", []))]}


def _canal(rede):
    c = _conf()
    x = next((x for x in c.get("canais", []) if x["id"] == (c.get("escolha") or {}).get(rede)), None)
    if not x:
        raise Erro(f"O {buffer.REDES[rede]} ainda não está ligado no Buffer.")
    if x["problema"]:
        raise Erro(f"{buffer.REDES[rede]}: {x['problema']}")
    return x


# ---------------------------------------------------------------- o que cada historia guarda

def _arquivo(hid):
    return banco.pasta(hid) / "envios.json"


def _video(hid, eid):
    if not re.fullmatch(r"[0-9a-f]{10}", eid or ""):
        raise NaoAchei("Postagem não encontrada.")
    return banco.pasta(hid) / "envios" / f"{eid}.mp4"


@contextmanager
def _mexendo(hid):
    """Abre, deixa mudar e guarda. A tranca vale tambem para o processo que envia."""
    if not (banco.pasta(hid) / "historia.json").exists():
        raise NaoAchei("História não encontrada.")
    with open(banco.pasta(hid) / ".trava-envios", "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        lista = ler_json(_arquivo(hid)) or []
        yield lista
        gravar_json(_arquivo(hid), lista)


def _mudar(hid, eid, funcao):
    with _mexendo(hid) as lista:
        e = _achar(lista, eid)
        funcao(e)
        return e


def _achar(lista, eid):
    for e in lista:
        if e["id"] == eid:
            return e
    raise NaoAchei("Essa postagem não existe mais.")


def listar(hid):
    return [_vista(hid, e) for e in sorted(ler_json(_arquivo(hid)) or [], key=lambda e: (-e["quando"], -e["criado"])) if not e.get("fora")]


def _vista(hid, e):
    return {**{k: e[k] for k in ("id", "quando", "ia")}, "titulo": e.get("titulo"), "texto": completo(e), "sem_hashtag": sem_hashtag(e["texto"]), "video": _video(hid, e["id"]).exists(),
            "redes": [{"rede": r, "nome": buffer.REDES.get(r, "Kwai"), **{k: x.get(k) for k in ("estado", "conta", "link", "erro", "quando")}} for r, x in e["redes"].items()]}


def completo(e):
    return "\n\n".join(x for x in (e["texto"], " ".join(e["hashtags"])) if x)


def sem_hashtag(texto):
    """No Kwai, video com hashtag fica fora do programa que paga."""
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"[ \t]*" + RE_HASHTAG.pattern, "", texto)).strip()


def ativas(hid):
    return [e for e in ler_json(_arquivo(hid)) or [] if any(x["estado"] in ATIVOS for r, x in e["redes"].items())]


def proxima(hid):
    """Quando sai a proxima postagem desta historia, ou None."""
    return min((e["quando"] for e in ativas(hid)), default=None)


def ja_saiu(hid, redes):
    """{rede: quando} das redes escolhidas em que esta historia ja foi ao ar, mesmo que a postagem tenha saido da lista."""
    achadas = {}
    for e in ler_json(_arquivo(hid)) or []:
        for r, x in e["redes"].items():
            if r in redes and x["estado"] == "postado":
                achadas[r] = max(achadas.get(r, 0), min(time.time(), x.get("quando") or e["quando"]))      # o Kwai pode ter ido antes da hora
    return achadas


def rascunho(dono):
    """Hashtags da ultima postagem da pessoa, para nao digitar de novo."""
    todos = [e for h in banco.listar(dono) for e in ler_json(_arquivo(h["id"])) or []]
    return " ".join(max(todos, key=lambda e: e["criado"])["hashtags"]) if todos else ""


def _hashtags(texto):
    achadas = []
    for p in re.split(r"[\s,;]+", str(texto or "")):
        p = p.strip("#.")
        if p and not re.fullmatch(r"\w{1,60}", p):
            raise Erro(f"“{p[:30]}” não serve como hashtag: use só letras e números, sem espaço nem traço.")
        if p and f"#{p}".lower() not in [x.lower() for x in achadas]:
            achadas.append(f"#{p}")
    return achadas


def agendar(h, d, quem):
    """Confere tudo antes de guardar. Devolve o id da postagem; quem chama poe o envio na fila."""
    hid = h["id"]
    escolhidas = [r for r in (*buffer.REDES, "kwai") if r in (d.get("redes") or [])]
    if not escolhidas:
        raise Erro("Escolha pelo menos uma rede.")
    if banco.tela_de(h) == "horizontal":
        raise Erro("Vídeo horizontal não sai por aqui: o Buffer só publica Shorts. Baixe e envie pelo YouTube Studio.")
    pronto = ler_json(banco.pasta(hid) / "saida" / "final.json")
    final = banco.pasta(hid) / "saida" / "final.mp4"
    if not pronto or not final.exists():
        raise Erro("Gere o vídeo final antes de agendar.")
    if pronto["rev"] != h["rev"]:
        raise Erro("Você mudou a história depois do último vídeo final. Gere de novo antes de agendar.")
    texto = re.sub(r"\n{3,}", "\n\n", str(d.get("texto") or "").replace("\r", "")).strip()
    titulo = " ".join(str(d.get("titulo") or "").split()) if "youtube" in escolhidas else None
    e = {"id": secrets.token_hex(5), "quando": int(banco._num(d.get("quando"))), "texto": texto, "hashtags": _hashtags(d.get("hashtags")), "ia": bool(d.get("ia", True)),
         "titulo": titulo, "por": quem["id"], "criado": int(time.time()), "rev": h["rev"], "asset": None, "redes": {}}
    pelo_buffer = [r for r in escolhidas if r in buffer.REDES]
    if e["quando"] < time.time() + (FOLGA if pelo_buffer else 0):
        raise Erro("Marque para daqui a pelo menos 10 minutos: o vídeo precisa de tempo para subir." if pelo_buffer else "Essa hora já passou.")
    if e["quando"] > time.time() + 366 * 86400:
        raise Erro("Marque uma data dentro de um ano.")
    if pelo_buffer and not texto and not e["hashtags"]:
        raise Erro("Escreva o texto da postagem.")
    if pelo_buffer and len(RE_HASHTAG.findall(completo(e))) > MAX_HASHTAGS:
        raise Erro(f"Use até {MAX_HASHTAGS} hashtags, contando as que estão no texto. É o limite do TikTok.")
    if final.stat().st_size > buffer.MAX_MB << 20 and pelo_buffer:
        raise Erro(f"O vídeo tem mais de {buffer.MAX_MB} MB, o limite de envio do Buffer.")
    if pelo_buffer:
        _chave()
    if "youtube" in escolhidas:
        _serve_no_youtube(titulo, completo(e), pronto["dur"])
    for r in pelo_buffer:
        if len(completo(e)) > LIMITES[r]:
            raise Erro(f"O texto passou de {LIMITES[r]} letras, o limite do {buffer.REDES[r]}.")
        c = _canal(r)
        e["redes"][r] = {"estado": "espera", "canal": c["id"], "org": c["org"], "conta": c["nome"]}
    if "kwai" in escolhidas:
        e["redes"]["kwai"] = {"estado": "mao"}
    saiu = ja_saiu(hid, escolhidas)
    if saiu and not d.get("repetir"):
        nomes = [f"{buffer.REDES.get(r, 'Kwai')} em {time.strftime('%d/%m', time.localtime(t))}" for r, t in saiu.items()]
        raise Conflito(f"Este vídeo já saiu no {', no '.join(nomes)}. Postar o mesmo vídeo de novo pode parecer spam.", ja=list(saiu))
    with _mexendo(hid) as lista:
        for r in pelo_buffer:                                # dois toques no botao nao viram duas postagens
            if any(x["redes"].get(r, {}).get("estado") in ATIVOS for x in lista):
                raise Erro(f"Esta história já está agendada no {buffer.REDES[r]}. Cancele aquela antes de marcar outra.")
        copia = _video(hid, e["id"])
        copia.parent.mkdir(exist_ok=True)
        try:
            os.link(final, copia)
        except OSError:
            shutil.copyfile(final, copia)
        lista.append(e)
        for velho in sorted((x for x in lista if not _precisa_do_video(x) and not _no_ar(x)), key=lambda x: x["criado"])[:-20]:
            lista.remove(velho)
    return e["id"], bool(pelo_buffer)


def _serve_no_youtube(titulo, texto, dur):
    if not titulo:
        raise Erro("Escreva o título do YouTube.")
    if len(titulo) > MAX_TITULO:
        raise Erro(f"O título do YouTube passou de {MAX_TITULO} letras.")
    if re.search("[<>]", titulo + texto):
        raise Erro("O YouTube não aceita os sinais < e >. Tire do título e do texto.")
    if len(texto.encode()) > LIMITES["youtube"]:             # o limite deles e em bytes: letra com acento conta duas vezes
        raise Erro("O texto ficou comprido demais para o YouTube.")
    if dur > MAX_SHORT:
        raise Erro("Para o YouTube, o vídeo precisa ter até 3 minutos.")


def _precisa_do_video(e):
    return any(x["estado"] in ("espera", "enviando", "incerto", "erro", "mao") for x in e["redes"].values())


def _no_ar(e):
    return any(x["estado"] == "postado" for x in e["redes"].values())


def _limpar_video(hid, e):
    if not _precisa_do_video(e):
        _video(hid, e["id"]).unlink(missing_ok=True)


# ---------------------------------------------------------------- envio (roda no processo a parte, pela fila)

def enviar(hid, eid):
    chave = _chave()
    e = _achar(ler_json(_arquivo(hid)) or [], eid)
    alvos = [r for r, x in e["redes"].items() if x["estado"] == "espera"]
    por = lambda r, **m: _mudar(hid, eid, lambda x: x["redes"][r].update(m))
    try:
        for org in dict.fromkeys(e["redes"][r]["org"] for r in alvos):
            feito = e["asset"] if e["asset"] and e["asset"]["org"] == org and time.time() - e["asset"]["em"] < 6 * 86400 else None
            if not feito:
                avisar(etapa="Enviando ao Buffer", feito=0, total=1)
                nome = re.sub(r"[^\w -]", "", banco.ler(hid)["titulo"]).strip()[:60] or "video"
                num = buffer.subir(chave, org, _video(hid, eid), f"{nome}.mp4", lambda a, b: avisar(etapa="Enviando ao Buffer", feito=a, total=b))
                feito = {"id": num, "org": org, "em": int(time.time())}
                e = _mudar(hid, eid, lambda x: x.update(asset=feito))
            for r in [r for r in alvos if e["redes"][r]["org"] == org]:
                if e["quando"] < time.time() + 45:
                    por(r, estado="erro", erro="A hora marcada passou antes de o vídeo terminar de subir. Agende de novo.")
                    continue
                avisar(etapa=f"Agendando no {buffer.REDES[r]}")
                por(r, estado="enviando", erro=None)
                try:
                    por(r, estado="agendado", post=buffer.criar(chave, r, e["redes"][r]["canal"], completo(e), feito["id"], e["quando"], e["ia"], e.get("titulo")))
                except buffer.SemResposta as x:
                    por(r, estado="incerto", erro=str(x))
                except Erro as x:
                    por(r, estado="erro", erro=str(x))
    except Erro as x:                                        # nem chegou a criar: vale para todas as que esperavam
        parou(hid, eid, str(x))
    _limpar_video(hid, _achar(ler_json(_arquivo(hid)), eid))
    avisar(pronto={})


def parou(hid, eid, motivo):
    """O envio acabou no meio. O que ja tinha saido para o Buffer fica em duvida; o resto nao foi."""
    def f(e):
        for x in e["redes"].values():
            if x["estado"] == "enviando":
                x.update(estado="incerto", erro="A conexão caiu no meio.")
            elif x["estado"] == "espera":
                x.update(estado="erro", erro=motivo)
    _mudar(hid, eid, f)


def retomar():
    """Ao ligar o servidor: devolve [(hid, eid, dono)] do que ainda precisa ser enviado e acerta o que ficou pela metade."""
    faltam = []
    for p in HISTORIAS.glob("*/envios.json"):
        try:
            faltam += _retomar_uma(p)
        except (OSError, Erro) as x:                     # sem disco nao da para acertar: a pagina precisa abrir mesmo assim
            print(f"Nao consegui retomar {p}: {x}", file=sys.stderr)
    return faltam


def _retomar_uma(p):
    faltam, hid, dono = [], p.parent.name, (ler_json(p.parent / "historia.json") or {}).get("dono")
    for e in ler_json(p) or []:
        estados = [x["estado"] for x in e["redes"].values()]
        if "enviando" in estados:
            _mudar(hid, e["id"], lambda x: [r.update(estado="incerto", erro="O servidor desligou no meio.") for r in x["redes"].values() if r["estado"] == "enviando"])
        if "espera" in estados:
            faltam.append((hid, e["id"], dono))
    return faltam


# ---------------------------------------------------------------- conferir, tentar de novo e cancelar

def conferir(hid, agora=False):
    """Pergunta ao Buffer como estao as postagens cuja hora ja passou, no maximo uma vez por minuto. agora = todas as agendadas."""
    for e in ler_json(_arquivo(hid)) or []:
        novos, perguntou = {}, False
        if not agora and time.time() - e.get("visto", 0) < 60:
            continue
        for r, x in e["redes"].items():
            if x["estado"] == "incerto":
                perguntou = True
                achado = buffer.procurar(_chave(), x["org"], x["canal"], completo(e), e["quando"])
                if achado:
                    novos[r] = {"estado": "agendado", "post": achado, "erro": None}
            elif x["estado"] == "agendado" and (agora or (x.get("quando") or e["quando"]) < time.time()):
                perguntou = True
                v = buffer.ver(_chave(), x["post"])
                novos[r] = {**{k: v[k] for k in ("estado", "link", "erro")}, "quando": v["quando"] if v["quando"] and abs(v["quando"] - e["quando"]) > 60 else None} if v else \
                    {"estado": "cancelado", "erro": "Apagada no site do Buffer."}
        if perguntou:
            e = _mudar(hid, e["id"], lambda y, n=novos: (y.update(visto=int(time.time())), [y["redes"][r].update(m) for r, m in n.items()]))
            _limpar_video(hid, e)


def de_novo(hid, eid):
    """Volta para a fila so o que deu errado. O que ficou em duvida e procurado no Buffer antes: nada sai duas vezes."""
    e = _achar(ler_json(_arquivo(hid)) or [], eid)
    if e["quando"] < time.time() + 60:
        raise Erro("A hora marcada já passou. Cancele e agende de novo.")
    achados = {r: buffer.procurar(_chave(), x["org"], x["canal"], completo(e), e["quando"]) for r, x in e["redes"].items() if x["estado"] == "incerto"}
    prontas = {r: _canal(r) for r, x in e["redes"].items() if x["estado"] == "erro" or r in achados and not achados[r]}

    def f(y):
        for r, post in achados.items():
            if post:
                y["redes"][r].update(estado="agendado", post=post, erro=None)
        for r, c in prontas.items():
            y["redes"][r].update(estado="espera", erro=None, canal=c["id"], org=c["org"], conta=c["nome"])
    _mudar(hid, eid, f)
    return bool(prontas)


def cancelar(hid, eid):
    """Tira do Buffer o que ainda nao foi ao ar. Quem chama ja parou o envio, se ele estava andando."""
    e = _achar(ler_json(_arquivo(hid)) or [], eid)
    novos = {}
    for r, x in e["redes"].items():
        if x["estado"] in ("espera", "erro", "mao"):
            novos[r] = {"estado": "cancelado", "erro": None}
        elif x["estado"] in ("enviando", "incerto", "agendado"):
            post = x.get("post") or buffer.procurar(_chave(), x["org"], x["canal"], completo(e), e["quando"])
            v = post and buffer.ver(_chave(), post)
            if v and v["estado"] == "postado":
                novos[r] = {"estado": "postado", "link": v["link"], "erro": None}
            else:
                if v:
                    buffer.apagar(_chave(), post)
                novos[r] = {"estado": "cancelado", "erro": None}
        if r in novos:                                       # guarda uma por uma: se a proxima falhar, esta ja conta
            e = _mudar(hid, eid, lambda y, r=r: y["redes"][r].update(novos[r]))
    _limpar_video(hid, e)
    return e


def marcar_kwai(hid, eid, postado):
    def f(e):
        if "kwai" not in e["redes"]:
            raise Erro("Esta postagem não inclui o Kwai.")
        e["redes"]["kwai"]["estado"] = "postado" if postado else "mao"
    _mudar(hid, eid, f)                                      # a copia do video fica: da para voltar atras


def video(hid, eid):
    p = _video(hid, eid)
    return p if p.exists() else banco.pasta(hid) / "saida" / "final.mp4"


def tirar(hid, eid):
    """Some da lista o que ja terminou. O que foi ao ar continua anotado, para avisar se a pessoa agendar de novo."""
    with _mexendo(hid) as lista:
        e = _achar(lista, eid)
        if any(x["estado"] in (*ATIVOS, "mao") for x in e["redes"].values()):
            raise Erro("Cancele a postagem antes de tirar da lista.")
        if _no_ar(e):
            e["fora"] = True
        else:
            lista.remove(e)
    _video(hid, eid).unlink(missing_ok=True)


def proximas():
    """Para o administrador: tudo que ainda vai sair nas contas dele, de qualquer pessoa."""
    nomes = {u["id"]: u["nome"] for u in contas.listar()}
    todas = [{"historia": p.parent.name, **{k: v for k, v in _vista(p.parent.name, e).items() if k in ("id", "quando", "texto")}, "por": nomes.get(e["por"], "Alguém"),
              "redes": [buffer.REDES[r] for r, x in e["redes"].items() if x["estado"] in ATIVOS]} for p in HISTORIAS.glob("*/envios.json") for e in ativas(p.parent.name)]
    return sorted(todas, key=lambda e: e["quando"])

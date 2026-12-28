"""Conversa com o Buffer (https://developers.buffer.com): canais ligados, envio do video e postagens com data.

So este arquivo conhece os nomes da API deles. A chave vai apenas para api.buffer.com e uploads.buffer.com.
Criar uma postagem nunca e repetido sozinho: sem resposta clara, quem chama recebe SemResposta e confere antes de tentar de novo.
"""
import base64
import http.client
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import VERSAO
from .ferramentas import Erro

API = os.environ.get("CRECROLE_BUFFER_API", "https://api.buffer.com")
ENVIO = os.environ.get("CRECROLE_BUFFER_ENVIO", "https://uploads.buffer.com/uploads")
REDES = {"tiktok": "TikTok", "instagram": "Instagram", "youtube": "YouTube", "facebook": "Facebook"}
MAX_MB = 100                                     # o que cabe num envio so
PERMISSOES = "account:read, posts:read, posts:write, assets:read e assets:write"


class SemResposta(Erro):
    """O pedido saiu daqui e nao da para saber se o Buffer recebeu."""


class SemChave(Erro):
    """A chave nao vale mais."""


def _pedir(url, corpo, chave, cabecalhos, limite):
    req = urllib.request.Request(url, data=corpo, method="POST", headers={
        "Authorization": f"Bearer {chave}", "User-Agent": f"Crecrole/{VERSAO}", "Accept": "application/json", **cabecalhos})
    try:
        with urllib.request.urlopen(req, timeout=limite) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        diz = _motivo(e)
        if e.code == 401:
            raise SemChave("O Buffer não aceitou a chave. Crie outra no site dele e ligue de novo em Redes sociais.") from None
        if e.code == 403:
            raise Erro(f"A chave do Buffer não tem permissão para isto. Crie outra com {PERMISSOES}.") from None
        if e.code == 429:
            s = int(e.headers.get("Retry-After") or 60) if str(e.headers.get("Retry-After") or "60").isdigit() else 60
            raise Erro(f"O Buffer pediu para esperar {f'{s} segundos' if s < 90 else f'{round(s / 60)} minutos' if s < 5400 else f'{round(s / 3600)} horas'}: foram pedidos demais.") from None
        if e.code in (413, 415, 422):
            raise Erro(f"O Buffer não aceitou o arquivo do vídeo{diz}.") from None
        if e.code >= 500:
            raise SemResposta(f"O Buffer está com problema (erro {e.code}).") from None
        raise Erro(f"O Buffer recusou o pedido (erro {e.code}){diz}.") from None
    except urllib.error.URLError as e:
        nem_saiu = isinstance(e.reason, (socket.gaierror, ConnectionRefusedError, ssl.SSLCertVerificationError)) or "Tunnel connection failed" in str(e.reason)
        raise (Erro if nem_saiu else SemResposta)("O servidor não conseguiu falar com o Buffer. Confira a internet dele e tente de novo.") from None
    except (TimeoutError, ConnectionError, http.client.HTTPException, ValueError) as e:
        raise SemResposta(f"O Buffer não respondeu direito ({type(e).__name__}).") from None


def _motivo(e):
    try:
        d = json.loads(e.read(4000))
        m = d.get("message") or d.get("error") or (d.get("errors") or [{}])[0].get("message")
        return f": {str(m)[:200]}" if m else ""
    except (ValueError, OSError, AttributeError, IndexError):
        return ""


def _graphql(chave, texto, variaveis=None, limite=30):
    r = _pedir(API, json.dumps({"query": texto, "variables": variaveis or {}}).encode(), chave, {"Content-Type": "application/json"}, limite)
    if r.get("errors"):
        x = r["errors"][0]
        codigo, diz = (x.get("extensions") or {}).get("code"), str(x.get("message") or "")[:200]
        if codigo == "UNAUTHORIZED":
            raise SemChave("O Buffer não aceitou a chave. Crie outra no site dele e ligue de novo em Redes sociais.")
        if codigo == "FORBIDDEN":
            raise Erro(f"A chave do Buffer não tem permissão para isto. Crie outra com {PERMISSOES}.")
        if codigo == "NOT_FOUND":
            return None
        if codigo == "RATE_LIMIT_EXCEEDED":
            raise Erro("O Buffer pediu para esperar um pouco: foram pedidos demais.")
        raise (SemResposta if codigo == "UNEXPECTED" else Erro)(f"O Buffer respondeu com erro: {diz}")
    return r.get("data") or {}


def _hora(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _ts(texto):
    try:
        return int(datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()) if texto else None
    except ValueError:
        return None


# ---------------------------------------------------------------- contas ligadas

def canais(chave):
    """[{id, rede, nome, org, problema}] das redes que o Crecrole usa. problema = por que nao da para agendar ali, ou None."""
    achados = []
    for org in (_graphql(chave, "query { account { organizations { id name } } }").get("account") or {}).get("organizations") or []:
        d = _graphql(chave, """query($org: OrganizationId!) { channels(input: { organizationId: $org }) {
            id name displayName service type isDisconnected isLocked isQueuePaused } }""", {"org": org["id"]}) or {}
        for c in d.get("channels") or []:
            if c["service"] in REDES:
                achados.append({"id": c["id"], "rede": c["service"], "nome": c.get("displayName") or c["name"], "org": org["id"], "problema": _problema(c)})
    return achados


def _problema(c):
    if c.get("isDisconnected"):
        return "A ligação caiu. Reconecte esta conta no site do Buffer."
    if c.get("isLocked"):
        return "O Buffer travou esta conta: o plano não cobre tantas contas."
    if c["service"] == "instagram" and c.get("type") == "profile":
        return "Conta pessoal: o Buffer só manda lembrete. Mude o Instagram para profissional."
    if c["service"] == "facebook" and c.get("type") == "group":
        return "É um grupo: o Buffer só manda lembrete. Ligue uma Página."
    if c.get("isQueuePaused"):
        return "A fila desta conta está em pausa no Buffer. Tire a pausa lá."
    return None


# ---------------------------------------------------------------- video

class _Leitor:
    """Entrega o arquivo aos poucos e conta quanto ja foi."""

    def __init__(self, f, total, aviso):
        self.f, self.total, self.aviso, self.feito, self.dito = f, total, aviso, 0, -1

    def read(self, n=-1):
        b = self.f.read(n if 0 < n <= 1 << 18 else 1 << 18)
        self.feito += len(b)
        if self.aviso and self.feito * 50 // self.total != self.dito:
            self.dito = self.feito * 50 // self.total
            self.aviso(self.feito, self.total)
        return b


def subir(chave, org, arquivo, nome, aviso=None):
    """Envia o video e devolve o numero dele no Buffer, pronto para usar em varias postagens."""
    arquivo = Path(arquivo)
    tam = arquivo.stat().st_size
    if tam > MAX_MB * 1024 * 1024:
        raise Erro(f"O vídeo tem mais de {MAX_MB} MB, o limite de envio do Buffer.")
    ficha = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in (("filename", nome), ("organizationId", org)))
    with open(arquivo, "rb") as f:
        r = _pedir(ENVIO, _Leitor(f, tam, aviso), chave, {"Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                   "Content-Length": str(tam), "Upload-Length": str(tam), "Upload-Metadata": ficha}, 180)
    if not r.get("id"):
        raise Erro("O Buffer recebeu o vídeo, mas não devolveu o número dele. Tente de novo.")
    espera, ate = 5, time.monotonic() + 600
    estado = r.get("status") or "ready"
    while estado == "processing" and time.monotonic() < ate:
        time.sleep(espera)
        espera = min(60, espera * 2)
        d = _graphql(chave, "query($org: OrganizationId!, $ids: [AssetId!]!) { assets(input: { organizationId: $org, ids: $ids }) { edges { node { id status } } } }",
                     {"org": org, "ids": [r["id"]]}) or {}
        estado = next((x["node"]["status"] for x in (d.get("assets") or {}).get("edges") or []), "processing")
    if estado != "ready":
        raise Erro("O Buffer não conseguiu ler o vídeo. Gere o vídeo final de novo e tente outra vez.")
    return r["id"]


# ---------------------------------------------------------------- postagens

def _detalhes(rede, ia, titulo):
    """O rotulo de IA vai para TikTok e Instagram. Para o Facebook, o Buffer nao tem esse campo. No YouTube, desenho nao precisa de aviso.
    No YouTube, o Buffer exige titulo e categoria (1 = Filmes e animacao); "short" so vale para video em pe de ate 3 minutos."""
    return {"tiktok": {"tiktok": {"isAiGenerated": ia}},
            "instagram": {"instagram": {"type": "reel", "shouldShareToFeed": True, "isAiGenerated": ia}},
            "youtube": {"youtube": {"type": "short", "title": titulo, "categoryId": "1", "madeForKids": False, "isAiGenerated": False}},
            "facebook": {"facebook": {"type": "reel"}}}[rede]


def criar(chave, rede, canal, texto, video, quando, ia, titulo=None):
    """Cria a postagem com data e devolve o numero dela."""
    d = _graphql(chave, """mutation($p: CreatePostInput!) { createPost(input: $p) { __typename
        ... on PostActionSuccess { post { id status dueAt } } ... on MutationError { message } } }""",
                 {"p": {"channelId": canal, "text": texto, "schedulingType": "automatic", "mode": "customScheduled", "dueAt": _hora(quando),
                        "needsApproval": False, "assets": [{"video": {"id": video}}], "metadata": _detalhes(rede, ia, titulo)}})
    r = (d or {}).get("createPost") or {}
    if (r.get("post") or {}).get("id"):
        return r["post"]["id"]
    diz = str(r.get("message") or "").strip()[:300]
    if r.get("__typename") == "LimitReachedError":
        raise Erro(f"O Buffer chegou ao limite desta conta. No plano grátis, cabem 10 postagens na fila de cada rede{', e o YouTube aceita 2 por dia' if rede == 'youtube' else ''}. ({diz})")
    if not r:
        raise SemResposta("O Buffer respondeu sem dizer se criou a postagem.")
    raise Erro(f"O Buffer recusou: {diz or r.get('__typename')}")


SITUACAO = {"scheduled": "agendado", "sending": "agendado", "sent": "postado", "error": "erro", "draft": "agendado", "needs_approval": "agendado"}


def ver(chave, post):
    """{estado, quando, link, erro}, ou None se a postagem nao existe mais la."""
    d = _graphql(chave, "query($id: PostId!) { post(input: { id: $id }) { id status dueAt externalLink error { message } } }", {"id": post})
    p = (d or {}).get("post")
    return p and {"estado": SITUACAO.get(p["status"], "agendado"), "quando": _ts(p.get("dueAt")), "link": p.get("externalLink"),
                  "erro": (p.get("error") or {}).get("message")}


def procurar(chave, org, canal, texto, quando):
    """O numero da postagem com este texto e esta hora, se ela existir. Serve para nao postar duas vezes depois de uma queda."""
    d = _graphql(chave, """query($e: PostsInput!) { posts(first: 50, input: $e) { edges { node { id text dueAt } } } }""",
                 {"e": {"organizationId": org, "sort": [{"field": "createdAt", "direction": "desc"}],
                        "filter": {"channelIds": [canal], "status": ["scheduled", "sending", "sent", "error"]}}}) or {}
    for x in (d.get("posts") or {}).get("edges") or []:
        n = x["node"]
        if " ".join(n["text"].split()) == " ".join(texto.split()) and abs((_ts(n.get("dueAt")) or 0) - quando) < 120:
            return n["id"]
    return None


def apagar(chave, post):
    """Tira da fila do Buffer. Ja nao existir tambem serve."""
    d = _graphql(chave, """mutation($p: DeletePostInput!) { deletePost(input: $p) { __typename
        ... on DeletePostSuccess { id } ... on MutationError { message } } }""", {"p": {"id": post}})
    r = (d or {}).get("deletePost") or {}
    if d is not None and r.get("__typename") != "DeletePostSuccess":
        raise Erro(f"O Buffer não cancelou: {r.get('message') or 'sem motivo'}")

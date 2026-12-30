"""Quem pode entrar: usuarios, senhas, sessoes e o codigo do primeiro acesso.

    python -m crecrole.contas codigo           codigo para criar o administrador (so enquanto nao houver ninguem)
    python -m crecrole.contas senha <nome>     senha provisoria para quem esqueceu, inclusive o administrador

Tudo e lido do disco a cada pedido: o que o terminal muda vale na hora, e o que se perde ao reiniciar e so a contagem de erros.
"""
import base64
import fcntl
import hashlib
import hmac
import os
import re
import secrets
import sys
import threading
import time
from contextlib import contextmanager

from .config import CONTAS
from .ferramentas import Erro, NaoAchei, gravar_json, ler_json
from .roteiro import simples

USUARIOS, SESSOES, CODIGO, SONS = (CONTAS / f"{n}.json" for n in ("usuarios", "sessoes", "codigo", "sons"))
COOKIE = "crecrole_sessao"
DIA = 86400
DURA = 60 * DIA                                  # a sessao vence depois de 60 dias sem uso
PROVISORIA = 7 * DIA
MINIMO = 8
MAX_USUARIOS = 50
PALAVRAS = ("aboio acude aroeira arapuca baiao balaio barro bodoque brasa cabaca cacimba cajado cajueiro candeia cangaco carcara "
            "catavento cerca chocalho cordel couro cuia embira enxada facho farinha feira fogueira gaita galope gibao graveto "
            "jangada jandaia jumento jurema lajedo lamparina lua mandacaru moringa novena palmatoria peneira pilao poeira porteira "
            "quartinha rapadura redemoinho repente rede sabia sanfona seriema serrote sertao sino tacho tapera tijolo umbuzeiro "
            "vaqueiro varanda vereda viola xique").split()


class Fora(Erro):
    """Falta entrar, ou nao tem permissao (a tela recebe 401 ou 403)."""

    def __init__(self, texto, codigo=403):
        super().__init__(texto)
        self.codigo = codigo


@contextmanager
def _mexendo():
    """Um de cada vez, tambem entre o servidor e o comando do terminal."""
    CONTAS.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(CONTAS / ".trava", "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _guardar(caminho, dados):
    gravar_json(caminho, dados, 0o600)


def _todos():
    """Um arquivo estragado nao pode virar "nenhum usuario": isso reabriria o primeiro acesso."""
    d = ler_json(USUARIOS)
    if d is None and USUARIOS.exists():
        raise Erro("O arquivo de usuários está estragado. Ninguém entra até ele ser consertado.")
    return d or {}


# ---------------------------------------------------------------- senhas

def _amassar(senha, sal, n=1 << 15):
    return hashlib.scrypt(senha.encode(), salt=sal, n=n, r=8, p=1, maxmem=64 << 20, dklen=32)


def _trancar(senha):
    sal = secrets.token_bytes(16)
    return "$".join(("scrypt", str(1 << 15), base64.b64encode(sal).decode(), base64.b64encode(_amassar(senha, sal)).decode()))


def _confere(senha, guardada):
    _, n, sal, certo = guardada.split("$")
    return hmac.compare_digest(_amassar(senha, base64.b64decode(sal), int(n)), base64.b64decode(certo))


NINGUEM = "$".join(("scrypt", str(1 << 15), base64.b64encode(b"0" * 16).decode(), base64.b64encode(b"0" * 32).decode()))


def _senha_boa(senha, nome):
    senha = str(senha or "")
    if len(senha) < MINIMO:
        raise Erro(f"A senha precisa de pelo menos {MINIMO} letras ou números.")
    if len(senha) > 200:
        raise Erro("Essa senha é comprida demais. O limite é 200 letras.")
    if len(set(senha)) < 4 or simples(senha) == simples(nome) or senha.lower() in ("12345678", "123456789", "1234567890", "crecrole", "senha123", "password"):
        raise Erro("Essa senha é fácil de adivinhar. Escolha outra.")
    return senha


def _provisoria():
    return "-".join([*(secrets.choice(PALAVRAS) for _ in range(3)), str(secrets.randbelow(900) + 100)])


def _nome_bom(nome):
    nome = re.sub(r"\s+", " ", str(nome or "")).strip()
    if not re.fullmatch(r"[\w .-]{2,30}", nome) or len(simples(nome)) < 2:
        raise Erro("O nome precisa ter de 2 a 30 letras ou números.")
    return nome


def _achar(us, nome):
    chave = simples(nome)
    return next((u for u in us.values() if simples(u["nome"]) == chave), None) if chave else None


# ---------------------------------------------------------------- tentativas erradas

_porta, _erros = threading.Lock(), {}


@contextmanager
def _tentando(chave):
    """Depois de 5 erros seguidos, espera: 30 s, 1 min, 2 min... ate 15 min. Um teste de senha por vez."""
    with _porta:
        agora = time.monotonic()
        n, livre = _erros.get(chave, (0, 0))
        if livre > agora:
            s = int(livre - agora) + 1
            raise Fora(f"Muitas tentativas erradas. Espere {f'{s} segundos' if s < 100 else f'{s // 60 + 1} minutos'} e tente de novo.", 429)
        try:
            yield
        except Fora:
            n += 1
            if len(_erros) > 5000:
                _erros.clear()
            _erros[chave] = (n, agora + min(900, 30 * 2 ** (n - 5)) if n >= 5 else 0)
            raise
        _erros.pop(chave, None)


# ---------------------------------------------------------------- sessoes

def _marca(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _abrir(uid):
    token = secrets.token_urlsafe(32)
    with _mexendo():
        ss = {k: s for k, s in (ler_json(SESSOES) or {}).items() if s["ate"] > time.time()}
        ss[_marca(token)] = {"uid": uid, "ate": int(time.time() + DURA)}
        _guardar(SESSOES, ss)
    return token


def _fechar(sobra):
    """Guarda so as sessoes em que sobra(marca, sessao) e verdade."""
    with _mexendo():
        _guardar(SESSOES, {k: s for k, s in (ler_json(SESSOES) or {}).items() if sobra(k, s)})


def quem(token):
    """O usuario desta sessao, ou None. Cada dia de uso empurra o vencimento."""
    if not token:
        return None
    marca = _marca(token)
    s = (ler_json(SESSOES) or {}).get(marca)
    if not s or s["ate"] < time.time():
        return None
    u = _todos().get(s["uid"])
    if not u or not u["ativo"]:
        return None
    if s["ate"] < time.time() + DURA - DIA:
        with _mexendo():
            ss = ler_json(SESSOES) or {}
            if marca in ss:
                ss[marca]["ate"] = int(time.time() + DURA)
                _guardar(SESSOES, ss)
    return u


def sair(token, uid=None):
    """Fecha esta sessao; com uid, fecha todas as dessa pessoa."""
    _fechar(lambda k, s: s["uid"] != uid if uid else k != _marca(token or ""))


# ---------------------------------------------------------------- entrar

def vazio():
    return not _todos()


def codigo():
    """Codigo que prova que quem esta criando o administrador tem acesso ao terminal da VM. None se ja existe alguem."""
    with _mexendo():
        if _todos():
            return None
        d = ler_json(CODIGO)
        if not d:
            d = {"codigo": f"{secrets.randbelow(10 ** 4):04d}-{secrets.randbelow(10 ** 4):04d}"}
            _guardar(CODIGO, d)
        return d["codigo"]


def comecar(cod, nome, senha):
    """Cria o administrador. Devolve (usuario, token)."""
    with _tentando(" codigo"):
        certo = (ler_json(CODIGO) or {}).get("codigo")
        if not certo or not hmac.compare_digest(re.sub(r"\D", "", str(cod or "")).encode(), certo.replace("-", "").encode()):
            raise Fora("Esse código não confere. Use o que apareceu no fim da instalação.", 400)
    nome = _nome_bom(nome)
    senha = _trancar(_senha_boa(senha, nome))
    with _mexendo():
        if _todos():
            raise Fora("O administrador já foi criado. Entre com o seu nome e a sua senha.", 409)
        u = _novo(nome, senha, papel="admin")
        _guardar(USUARIOS, {u["id"]: u})
        CODIGO.unlink(missing_ok=True)
    return u, _abrir(u["id"])


def _novo(nome, senha, **mais):
    return {"id": secrets.token_hex(6), "nome": nome, "senha": senha, "papel": "usuario", "postar": False, "ativo": True,
            "trocar": False, "vale": None, "criado": int(time.time()), "entrou": None, **mais}


def entrar(nome, senha):
    """Devolve (usuario, token). O mesmo recado para nome e senha errados: nao conta quem existe."""
    nome, senha = str(nome or "")[:80], str(senha or "")[:200]
    with _tentando(simples(nome)):
        u = _achar(_todos(), nome)
        if not _confere(senha, u["senha"] if u else NINGUEM) or not u:
            raise Fora("O nome ou a senha não confere.", 400)
    if not u["ativo"]:
        raise Fora("O seu acesso está suspenso. Fale com o administrador.")
    if u["vale"] and u["vale"] < time.time():
        raise Fora("Essa senha provisória venceu. Peça outra ao administrador.")
    _mudar(u["id"], lambda x: x.update(entrou=int(time.time())))
    return u, _abrir(u["id"])


def _mudar(uid, funcao):
    with _mexendo():
        us = _todos()
        if uid not in us:
            raise NaoAchei("Essa pessoa não existe mais.")
        funcao(us[uid])
        _guardar(USUARIOS, us)
        return us[uid]


def trocar_senha(u, atual, nova, token):
    """Quem entrou com senha provisoria nao repete a atual. As outras sessoes caem."""
    if not u["trocar"]:
        with _tentando(simples(u["nome"])):
            if not _confere(str(atual or "")[:200], u["senha"]):
                raise Fora("A senha atual não confere.", 400)
    nova = _senha_boa(nova, u["nome"])
    if _confere(nova, u["senha"]):
        raise Erro("Escolha uma senha diferente da atual.")
    pronta = _trancar(nova)
    u = _mudar(u["id"], lambda x: x.update(senha=pronta, trocar=False, vale=None))
    _fechar(lambda k, s: s["uid"] != u["id"] or k == _marca(token or ""))
    return u


# ---------------------------------------------------------------- pessoas (so o administrador)

def listar():
    return sorted(_todos().values(), key=lambda u: (u["papel"] != "admin", simples(u["nome"])))


def criar(nome, postar=False):
    """Devolve (usuario, senha provisoria). A senha so aparece nesta hora."""
    nome, prov = _nome_bom(nome), _provisoria()
    trancada = _trancar(prov)
    with _mexendo():
        us = _todos()
        if _achar(us, nome):
            raise Erro("Já existe alguém com esse nome.")
        if len(us) >= MAX_USUARIOS:
            raise Erro(f"O limite é de {MAX_USUARIOS} pessoas.")
        u = _novo(nome, trancada, postar=bool(postar), trocar=True, vale=int(time.time() + PROVISORIA))
        us[u["id"]] = u
        _guardar(USUARIOS, us)
    return u, prov


def nova_senha(uid):
    prov = _provisoria()
    trancada = _trancar(prov)
    u = _mudar(uid, lambda x: x.update(senha=trancada, trocar=True, vale=int(time.time() + PROVISORIA)))
    sair(None, uid)
    with _porta:
        _erros.pop(simples(u["nome"]), None)
    return u, prov


def permitir(uid, d):
    def f(u):
        if u["papel"] == "admin":
            raise Erro("O administrador não pode ser suspenso nem perder permissões.")
        u.update({k: bool(d[k]) for k in ("postar", "ativo") if k in d})
    u = _mudar(uid, f)
    if not u["ativo"]:
        sair(None, uid)
    return u


def apagar(uid):
    with _mexendo():
        us = _todos()
        if uid not in us:
            raise NaoAchei("Essa pessoa não existe mais.")
        if us[uid]["papel"] == "admin":
            raise Erro("O administrador não pode ser apagado.")
        del us[uid]
        _guardar(USUARIOS, us)
    sair(None, uid)


# ---------------------------------------------------------------- de quem e cada som enviado

def dono_do_som(nome):
    return (ler_json(SONS) or {}).get(simples(nome))


def marcar_som(nome, uid):
    """uid None = o som foi apagado."""
    with _mexendo():
        d = ler_json(SONS) or {}
        d.pop(simples(nome), None)
        _guardar(SONS, {**d, simples(nome): uid} if uid else d)


def anotar_copia(uid):
    """Quando a pessoa baixou a copia de seguranca pela ultima vez."""
    with _mexendo():
        _guardar(CONTAS / "baixadas.json", {**(ler_json(CONTAS / "baixadas.json") or {}), uid: int(time.time())})


def principal(args):
    if args == ["codigo"]:
        c = codigo()
        print(f"CODIGO {c}" if c else "JA_TEM")
    elif len(args) >= 2 and args[0] == "senha":
        u = _achar(_todos(), " ".join(args[1:]))
        if not u:
            print("Nao existe ninguem com esse nome. Quem existe: " + (", ".join(simples(x["nome"]) for x in listar()) or "ninguem ainda"))
            return 1
        _, prov = nova_senha(u["id"])
        print(f"Senha provisoria de {simples(u['nome'])}, vale por 7 dias: {prov}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(principal(sys.argv[1:]))

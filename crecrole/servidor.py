"""Pagina web e rotas. So recebe pedidos, guarda e consulta: tudo que pesa vai para a fila."""
import errno
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from fastapi import Body, Depends, FastAPI, File, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import banco, conferencia, contas, copia, equalizador, midia, plano, postagem, som, voz
from .config import AMOSTRAS, DADOS, ESTATICO, HISTORIAS, MAX_ARQUIVO, MAX_ROTEIRO, MINIMOS, MUSICAS, SONS, VERSAO, criar_pastas
from .ferramentas import Conflito, Erro, NaoAchei, gravar_json, ler_json
from .fila import Fila
from .legenda import CORES
from .movimento import MOVIMENTOS
from .roteiro import simples

criar_pastas()
TMP = DADOS / "tmp"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir()
tempfile.tempdir = str(TMP)                          # envios grandes esperam no disco dos dados, nao no do container
for _p in HISTORIAS.glob("**/.tmp-*"):
    _p.unlink(missing_ok=True)



def eu(req: Request):
    return req.state.eu


def so_a_minha(req: Request):
    """Vale para toda rota com {hid}, sem precisar lembrar: a historia dos outros nao existe para voce, nem para o administrador."""
    if "hid" in req.path_params and banco.ler(req.path_params["hid"]).get("dono") != req.state.eu["id"]:
        raise NaoAchei("História não encontrada.")


def chefe(req: Request):
    if req.state.eu["papel"] != "admin":
        raise contas.Fora("Só o administrador pode fazer isso.")


def pode_postar(req: Request):
    """As contas de redes sao do administrador: so quem ele liberou agenda nelas."""
    if not ficha(req.state.eu)["postar"]:
        raise contas.Fora("Peça ao administrador para liberar as postagens para você.")


app = FastAPI(title="Crecrole", docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(so_a_minha)])


def envio_parou(t):
    """O processo que falava com o Buffer morreu ou deu erro: ninguem pode ficar "enviando" para sempre."""
    if t["tipo"] == "postar" and t["estado"] == "erro":
        try:
            postagem.parou(t["historia"], t["args"][0], t["erro"])
        except Erro:
            pass                                         # a historia foi apagada no meio


fila = Fila(envio_parou)
for _h, _e, _d in postagem.retomar():
    fila.pedir("postar", _h, [_e], dono=_d)
APERTO = 3e9                                         # bytes livres: abaixo disso, a limpeza guarda menos


def tirar_velharia():
    """Apaga cenas montadas ha mais de 10 dias (sao refeitas se precisar). Com pouco disco, ha mais de 1."""
    velho = time.time() - (1 if shutil.disk_usage(DADOS).free < APERTO else 10) * 86400
    for p in HISTORIAS.glob("*/cache/cenas/*.mp4"):
        try:
            if p.stat().st_mtime < velho:
                p.unlink()
        except OSError:
            pass


def rotina(espera=3600):
    """De hora em hora. A limpeza vem primeiro, e um passo que falha nunca impede os outros nem a proxima rodada."""
    vozes = 0
    while True:
        for passo in (tirar_velharia, lambda: copia.do_dia(APERTO)):
            try:
                passo()
            except Exception:                        # noqa: BLE001 - disco cheio, por exemplo
                traceback.print_exc()
        if time.time() - vozes > 86400 and voz.atualizar_vozes():
            vozes = time.time()
        time.sleep(espera)


threading.Thread(target=rotina, daemon=True, name="rotina").start()
NOMES = {n.strip().lower() for n in os.environ.get("CRECROLE_NOMES", "").split(",") if n.strip()}


def nome_conhecido(host):
    """So atende por IP, localhost, nome curto ou *.ts.net: um site de fora nao consegue se passar por este endereco."""
    host = re.sub(r":\d+$", "", (host or "").lower()).strip("[]")
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return bool(re.fullmatch(r"[a-z0-9-]+", host)) or host.endswith(".ts.net") or host in NOMES


ABERTAS = {"/", "/health", "/api/eu", "/api/entrar", "/api/comecar"}       # o resto todo exige sessao
SEM_SENHA_PROPRIA = {"/api/senha", "/api/sair"}                            # o que da para fazer com a senha provisoria


@app.middleware("http")
async def porteiro(req: Request, seguir):
    caminho = req.scope["path"]
    if not nome_conhecido(req.headers.get("host")):
        return JSONResponse({"erro": "Endereço não reconhecido."}, 421)
    if req.method not in ("GET", "HEAD"):
        if req.headers.get("x-crecrole") != "1":     # outro site aberto no navegador nao consegue mandar este cabecalho
            return JSONResponse({"erro": "Pedido recusado: abra pela página do Crecrole."}, 403)
        limite = copia.MAX_COPIA if caminho == "/api/copia/abrir" else MAX_ARQUIVO
        if int(req.headers.get("content-length") or 0) > limite:
            return JSONResponse({"erro": f"Arquivo grande demais. O limite é {limite >> 20} MB."}, 413)
    if not caminho.startswith("/s/"):
        try:
            req.state.eu = await run_in_threadpool(contas.quem, req.cookies.get(contas.COOKIE))
        except Erro as e:
            return JSONResponse({"erro": str(e)}, 500)
        if caminho not in ABERTAS:
            if not req.state.eu:
                return JSONResponse({"erro": "Entre com o seu nome e a sua senha."}, 401)
            if req.state.eu["trocar"] and caminho not in SEM_SENHA_PROPRIA:
                return JSONResponse({"erro": "Crie a sua senha para continuar."}, 401)
    r = await seguir(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; "
                                            "style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
    if caminho.startswith("/api/") and "cache-control" not in r.headers:
        r.headers["Cache-Control"] = "no-store"
    elif caminho.startswith("/s/"):             # confere a cada visita se mudou: atualizacao aparece na hora
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.exception_handler(OSError)
async def _erro_de_disco(_req, e):
    traceback.print_exception(e)
    if e.errno == errno.ENOSPC:
        return JSONResponse({"erro": "O disco do servidor está cheio. Apague histórias antigas ou libere espaço."}, 507)
    return JSONResponse({"erro": f"O servidor não conseguiu ler ou gravar um arquivo ({e.strerror or type(e).__name__})."}, 500)


@app.exception_handler(Erro)
async def _erro(_req, e):
    if isinstance(e, Conflito):
        return JSONResponse({"erro": str(e), **e.dados}, 409)
    return JSONResponse({"erro": str(e)}, e.codigo if isinstance(e, contas.Fora) else 404 if isinstance(e, NaoAchei) else 400)


# ---------------------------------------------------------------- entrar e pessoas

def ficha(u):
    return {"id": u["id"], "nome": u["nome"], "admin": u["papel"] == "admin", "postar": u["postar"] or u["papel"] == "admin"}


def lembrar(resp, req, token):
    """O navegador guarda a sessao; nenhum JavaScript consegue ler."""
    resp.set_cookie(contas.COOKIE, token, max_age=contas.DURA, httponly=True, samesite="lax",
                    secure="https" in (req.url.scheme, req.headers.get("x-forwarded-proto")))


@app.get("/api/eu")
def quem_sou(req: Request, resp: Response):
    u = req.state.eu
    if u:
        lembrar(resp, req, req.cookies[contas.COOKIE])       # empurra tambem o vencimento guardado no navegador
        return {"estado": "trocar" if u["trocar"] else "dentro", "eu": ficha(u)}
    return {"estado": "comecar" if contas.vazio() else "entrar", "eu": None}


@app.post("/api/comecar")
def comecar(req: Request, resp: Response, d: dict = Body(...)):
    u, token = contas.comecar(d.get("codigo"), d.get("nome"), d.get("senha"))
    banco.adotar(u["id"])
    lembrar(resp, req, token)
    return {"estado": "dentro", "eu": ficha(u)}


@app.post("/api/entrar")
def entrar(req: Request, resp: Response, d: dict = Body(...)):
    u, token = contas.entrar(d.get("nome"), d.get("senha"))
    lembrar(resp, req, token)
    return {"estado": "trocar" if u["trocar"] else "dentro", "eu": ficha(u)}


@app.post("/api/sair")
def sair(req: Request, resp: Response, d: dict = Body({})):
    contas.sair(req.cookies.get(contas.COOKIE), req.state.eu["id"] if d.get("todos") else None)
    resp.delete_cookie(contas.COOKIE)
    return {"ok": True}


@app.post("/api/senha")
def senha(req: Request, d: dict = Body(...)):
    u = contas.trocar_senha(req.state.eu, d.get("atual"), d.get("nova"), req.cookies.get(contas.COOKIE))
    return {"estado": "dentro", "eu": ficha(u)}


def pessoa(u):
    n, mb = banco.ocupa(u["id"])
    return {**ficha(u), "ativo": u["ativo"], "entrou": u["entrou"], "historias": n, "mb": mb, "provisoria": u["trocar"],
            "venceu": bool(u["vale"] and u["vale"] < time.time())}


@app.get("/api/pessoas", dependencies=[Depends(chefe)])
def pessoas():
    return [pessoa(u) for u in contas.listar()]


@app.post("/api/pessoas", dependencies=[Depends(chefe)])
def nova_pessoa(d: dict = Body(...)):
    u, prov = contas.criar(d.get("nome"), d.get("postar"))
    return {"pessoa": pessoa(u), "senha": prov}


@app.post("/api/pessoas/{uid}/senha", dependencies=[Depends(chefe)])
def senha_provisoria(uid: str, quem: dict = Depends(eu)):
    if uid == quem["id"]:
        raise Erro("Para a sua conta, use “Trocar a minha senha”.")
    u, prov = contas.nova_senha(uid)
    return {"pessoa": pessoa(u), "senha": prov}


@app.patch("/api/pessoas/{uid}", dependencies=[Depends(chefe)])
def permitir(uid: str, d: dict = Body(...)):
    return pessoa(contas.permitir(uid, d))


@app.delete("/api/pessoas/{uid}", dependencies=[Depends(chefe)])
def apagar_pessoa(uid: str):
    if any(postagem.ativas(h["id"]) for h in banco.listar(uid)):
        raise Erro("Essa pessoa tem postagem agendada nas suas contas. Cancele em Redes sociais antes de apagar.")
    contas.apagar(uid)
    for h in banco.listar(uid):
        fila.cancelar(historia=h["id"])
        banco.apagar(h["id"])
    copia.esquecer_pessoa(uid)
    return {"ok": True}


# ---------------------------------------------------------------- redes sociais (Buffer)

@app.get("/api/redes", dependencies=[Depends(pode_postar)])
def ver_redes(quem: dict = Depends(eu)):
    return {**postagem.redes(), "hashtags": postagem.rascunho(quem["id"]), "proximas": postagem.proximas() if quem["papel"] == "admin" else None}


@app.post("/api/redes", dependencies=[Depends(chefe)])
def ligar_redes(d: dict = Body(...), quem: dict = Depends(eu)):
    postagem.ligar(d.get("chave"))
    return ver_redes(quem)


@app.patch("/api/redes", dependencies=[Depends(chefe)])
def mudar_redes(d: dict = Body(...), quem: dict = Depends(eu)):
    if d.get("atualizar"):
        postagem.atualizar()
    for rede, canal in (d.get("escolha") or {}).items():
        postagem.escolher(rede, canal)
    return ver_redes(quem)


@app.delete("/api/redes", dependencies=[Depends(chefe)])
def desligar_redes(quem: dict = Depends(eu)):
    postagem.desligar()
    return ver_redes(quem)


@app.delete("/api/redes/{historia}/{eid}", dependencies=[Depends(chefe)])
def cancelar_nas_minhas_contas(historia: str, eid: str, quem: dict = Depends(eu)):
    """O administrador nao abre a historia dos outros, mas manda no que sai nas contas dele."""
    parar_e_cancelar(historia, eid)
    return ver_redes(quem)


def parar_e_cancelar(hid, eid):
    fila.cancelar_um("postar", hid, [eid])
    postagem.cancelar(hid, eid)


def mandar(hid, eid, quem):
    fila.pedir("postar", hid, [eid], dono=quem["id"])
    return postagem.listar(hid)


@app.get("/api/historias/{hid}/envios", dependencies=[Depends(pode_postar)])
def envios(hid: str):
    return postagem.listar(hid)


@app.post("/api/historias/{hid}/envios", dependencies=[Depends(pode_postar)])
def agendar(hid: str, d: dict = Body(...), quem: dict = Depends(eu)):
    eid, tem_buffer = postagem.agendar(banco.ler(hid), d, quem)
    return mandar(hid, eid, quem) if tem_buffer else postagem.listar(hid)


@app.post("/api/historias/{hid}/envios/conferir", dependencies=[Depends(pode_postar)])
def conferir_envios(hid: str, d: dict = Body({})):
    postagem.conferir(hid, bool(d.get("agora")))
    return postagem.listar(hid)


@app.post("/api/historias/{hid}/envios/{eid}/denovo", dependencies=[Depends(pode_postar)])
def tentar_envio(hid: str, eid: str, quem: dict = Depends(eu)):
    return mandar(hid, eid, quem) if postagem.de_novo(hid, eid) else postagem.listar(hid)


@app.patch("/api/historias/{hid}/envios/{eid}", dependencies=[Depends(pode_postar)])
def marcar_envio(hid: str, eid: str, d: dict = Body(...)):
    postagem.marcar_kwai(hid, eid, bool(d.get("kwai")))
    return postagem.listar(hid)


@app.delete("/api/historias/{hid}/envios/{eid}", dependencies=[Depends(pode_postar)])
def cancelar_envio(hid: str, eid: str, tirar: int = 0):
    if tirar:
        postagem.tirar(hid, eid)
    else:
        parar_e_cancelar(hid, eid)
    return postagem.listar(hid)


@app.get("/api/historias/{hid}/envios/{eid}.mp4", dependencies=[Depends(pode_postar)])
def video_do_envio(hid: str, eid: str):
    return entregar(postagem.video(hid, eid), nome=nome_do_video(hid) + ".mp4")


# ---------------------------------------------------------------- o que a tela recebe

def vista(h):
    raiz = banco.pasta(h["id"])
    r = plano.resumo_da_historia(h, raiz / "cache" / "voz")
    cenas = []
    for i, c in enumerate(h["cenas"]):
        cenas.append({**{k: c[k] for k in ("id", "texto", "imagens", "fundo", "clipe", "gravacao", "ajustes")},
                      "personagens": [{**f, "recortado": midia.recorte_de(raiz / "midia", f).exists()} for f in c["personagens"]],
                      "tipo": banco.tipo_de(c), "falta": banco.falta(c), "dur": r["durs"][i] if i < len(r["durs"]) else 0,
                      "falas": r["falas"][i] if i < len(r["falas"]) else []})
    return {**{k: h[k] for k in ("id", "titulo", "cor", "roteiro", "rev", "voz", "musica", "legenda")}, "cenas": cenas, "texto_rev": h.get("texto_rev", 0),
            "dur": r["dur"], "medida": r["medida"], "avisos": r["avisos"], "sugestoes": r["sugestoes"], "tela": banco.tela_de(h), "minimo": MINIMOS[banco.tela_de(h)],
            "guardadas": len(h["guardadas"]), "conferencia": conferencia.conferir(h), "saidas": saidas(h), "trabalhos": fila.ver(h["id"])}


def saidas(h):
    s = {}
    for f in ("previa", "final"):
        d = ler_json(banco.pasta(h["id"]) / "saida" / f"{f}.json")
        s[f] = {**d, "atual": d["rev"] == h["rev"]} if d else None
    return s


def mexer(hid, funcao, mudou=True):
    with banco.trava:
        h = banco.ler(hid)
        funcao(h)
        banco.salvar(h, mudou)
        return vista(h)


# ---------------------------------------------------------------- historias

@app.get("/api/historias")
def historias(quem: dict = Depends(eu)):
    lista = []
    for h in banco.listar(quem["id"]):
        capa = next((f for c in h["cenas"] for f in (*c["imagens"], c["clipe"], c["fundo"]) if f), None)
        lista.append({"id": h["id"], "titulo": h["titulo"], "cor": h["cor"], "tela": banco.tela_de(h), "cenas": len(h["cenas"]),
                      "faltam": sum(1 for c in h["cenas"] if banco.falta(c)), "capa": capa and capa["arq"], "saidas": saidas(h), "agendada": postagem.proxima(h["id"]),
                      "trabalhos": [t for t in fila.ver(h["id"]) if t["estado"] in ("espera", "fazendo")]})
    return lista


@app.post("/api/historias")
def criar(d: dict = Body(...), quem: dict = Depends(eu)):
    return vista(banco.nova(d.get("titulo"), quem["id"], d.get("tela") or "vertical"))


@app.get("/api/historias/{hid}")
def uma(hid: str):
    return vista(banco.ler(hid))


@app.delete("/api/historias/{hid}")
def tirar(hid: str):
    if postagem.ativas(hid):
        raise Erro("Esta história tem postagem agendada. Cancele a postagem antes de apagar a história.")
    fila.cancelar(historia=hid)
    volta = copia.antes_de_apagar(hid, APERTO)
    banco.apagar(hid)
    return {"ok": True, "volta": volta}


@app.patch("/api/historias/{hid}")
def mudar(hid: str, d: dict = Body(...)):
    def f(h):
        if "titulo" in d:
            h["titulo"] = banco.limpar_titulo(d["titulo"])
        if "tela" in d:
            banco.mudar_tela(h, d["tela"])
        if "roteiro" in d:
            texto = str(d["roteiro"])
            if len(texto) > MAX_ROTEIRO:
                raise Erro(f"O roteiro passou de {MAX_ROTEIRO} letras. Divida em mais de uma história.")
            if "texto_rev" in d and d["texto_rev"] != h.get("texto_rev", 0) and texto != h["roteiro"]:
                raise Conflito("Este roteiro mudou em outro aparelho.", roteiro=h["roteiro"], texto_rev=h.get("texto_rev", 0))
            banco.trocar_roteiro(h, texto)
        if "voz" in d:
            banco.ajustar_voz(h, d["voz"])
        if "legenda" in d:
            x, g = d["legenda"], h["legenda"]
            g.update({k: bool(x[k]) for k in ("ligada", "maiusculas") if k in x})
            if x.get("cor") in CORES:
                g["cor"] = x["cor"]
            if x.get("posicao") in ("baixo", "meio"):
                g["posicao"] = x["posicao"]
        if "musica" in d:
            x, m = d["musica"], h["musica"]
            if "arq" in x:
                if x["arq"] is not None and x["arq"] not in _musicas():
                    raise Erro("Essa música não existe mais.")
                m["arq"] = x["arq"]
            if "volume" in x:
                m["volume"] = round(min(1.0, max(0.0, banco._num(x["volume"]))), 3)
    return mexer(hid, f, mudou=set(d) != {"titulo"})


# ---------------------------------------------------------------- cenas e arquivos

@app.patch("/api/historias/{hid}/cenas/{cid}")
def mudar_cena(hid: str, cid: str, d: dict = Body(...)):
    return mexer(hid, lambda h: banco.ajustar_cena(banco.cena(h, cid), d))


@app.post("/api/historias/{hid}/cenas/{cid}/arquivo")
def enviar(hid: str, cid: str, papel: str = "auto", arquivo: UploadFile = File(...), quem: dict = Depends(eu)):
    banco.cena(banco.ler(hid), cid)                       # confere antes de gastar tempo com o arquivo
    M = banco.pasta(hid) / "midia"
    tmp = guardar_envio(arquivo)
    try:
        novo = midia.receber_som(tmp, arquivo.filename, M, 120) if papel == "gravacao" else \
            midia.receber_visual(tmp, arquivo.filename, M)
    finally:
        tmp.unlink(missing_ok=True)
    try:
        v = mexer(hid, lambda h: colocar(banco.cena(h, cid), papel, novo, M))
    except Erro:
        midia.apagar(M, novo["arq"])
        raise
    if papel.startswith("personagem"):
        fila.pedir("recorte", hid, [novo["arq"]], dono=quem["id"])
        v["trabalhos"] = fila.ver(hid)
    return v


def colocar(c, papel, f, M):
    if papel == "gravacao":
        trocar_um(c, "gravacao", f, M)
        return
    tipo = f.pop("tipo")
    if papel in ("imagem", "pose", "fundo", "personagem", "personagem_novo") and tipo != "imagem":
        raise Erro(f"“{f['nome']}” é um vídeo. Aqui vai uma imagem PNG, JPG ou WEBP.")
    if papel == "clipe" and tipo != "clipe":
        raise Erro(f"“{f['nome']}” é uma imagem. Aqui vai um vídeo MP4, MOV ou WEBM.")
    if papel == "auto":
        papel = "clipe" if tipo == "clipe" else "pose" if c["imagens"] else "imagem"
    if papel == "clipe":
        trocar_um(c, "clipe", f, M)
        c["ajustes"]["inicio"] = 0.0
        c["tipo"] = "clipe"
    elif papel == "fundo":
        trocar_um(c, "fundo", f, M)
        c["tipo"] = "camadas"
    elif papel in ("personagem", "personagem_novo"):
        if papel == "personagem_novo":
            for x in c["personagens"]:
                midia.apagar(M, x["arq"])
            c["personagens"] = []
        if len(c["personagens"]) >= 12:
            raise Erro("Cada cena aceita até 12 poses do personagem.")
        c["personagens"].append(f)
        c["tipo"] = "camadas"
    elif papel == "imagem":
        for x in c["imagens"]:
            midia.apagar(M, x["arq"])
        c["imagens"], c["tipo"] = [f], "imagem"
    elif papel == "pose":
        if len(c["imagens"]) >= 12:
            raise Erro("Cada cena aceita até 12 poses.")
        c["imagens"].append(f)
        c["tipo"] = "poses" if len(c["imagens"]) > 1 or c["tipo"] == "poses" else "imagem"
    else:
        raise Erro("Não sei onde colocar esse arquivo.")


def trocar_um(c, campo, f, M):
    if c[campo]:
        midia.apagar(M, c[campo]["arq"])
    c[campo] = f


@app.delete("/api/historias/{hid}/cenas/{cid}/arquivo/{arq}")
def tirar_arquivo(hid: str, cid: str, arq: str):
    def f(h):
        c = banco.cena(h, cid)
        if arq not in [x["arq"] for x in banco.fichas(c)]:
            raise NaoAchei("Esse arquivo já não existe mais.")
        for lista in ("imagens", "personagens"):
            c[lista] = [x for x in c[lista] if x["arq"] != arq]
        for campo in ("fundo", "clipe", "gravacao"):
            if c[campo] and c[campo]["arq"] == arq:
                c[campo] = None
        if not (c["imagens"] or c["personagens"] or c["fundo"] or c["clipe"]):
            c["tipo"] = ""
        elif c["tipo"] == "poses" and len(c["imagens"]) == 1:
            c["tipo"] = "imagem"
        midia.apagar(banco.pasta(hid) / "midia", arq)
    return mexer(hid, f)


@app.post("/api/historias/{hid}/distribuir")
def distribuir(hid: str, d: dict = Body(...)):
    """Diz para qual cena vai cada arquivo, pelo nome: 08.mp4, 8-1.png, cena 12 fundo.png. Sem numero: cenas vazias, em ordem."""
    h = banco.ler(hid)
    return distribuir_nomes([str(n) for n in d.get("nomes", [])][:1200], [bool(banco.falta(c)) for c in h["cenas"]],
                            [c["id"] for c in h["cenas"]])


RE_NUMERO = re.compile(r"^(?:cena|scene|c)?[\s_\-]*0*(\d{1,3})(?!\d)(?=$|[\s_\-.,()a-z])", re.I)


def ordem_natural(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", simples(s))]


def distribuir_nomes(nomes, vazias, ids):
    saida, soltos, tomadas = [], [], set()
    for nome in sorted(nomes, key=ordem_natural):
        base = simples(Path(nome).stem)
        video = Path(nome).suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi")
        audio = Path(nome).suffix.lower() in midia.AUDIOS
        m = RE_NUMERO.match(base)
        if m and int(m[1]) > 99 and len(ids) < 100:     # "720.png" numa historia curta nao e o numero de uma cena
            m = None
        n = int(m[1]) if m else 0
        resto = base[m.end():] if m else base
        papel = ("gravacao" if audio else "clipe" if video else "fundo" if re.search(r"fundo|cenario|background|\bbg\b", resto) else
                 "personagem" if re.search(r"personagem|boneco|recorte|character|\bchar\b", resto) else "pose")
        if 1 <= n <= len(ids):
            saida.append({"nome": nome, "cena": ids[n - 1], "numero": n, "papel": papel})
            tomadas.add(n - 1)
        elif m:
            saida.append({"nome": nome, "cena": None, "numero": n, "papel": papel})
        else:
            soltos.append((nome, papel if papel in ("clipe", "gravacao") else "imagem"))
    livres = [i for i, v in enumerate(vazias) if v and i not in tomadas]
    for nome, papel in soltos:
        i = livres.pop(0) if livres else None
        saida.append({"nome": nome, "cena": ids[i] if i is not None else None, "numero": i + 1 if i is not None else None, "papel": papel})
    primeiro = {"pose": "imagem", "personagem": "personagem_novo"}      # o 1o do lote troca o que havia; os outros sao poses
    vistos = set()
    for x in saida:
        if x["cena"] and x["papel"] in primeiro and (x["cena"], x["papel"]) not in vistos:
            vistos.add((x["cena"], x["papel"]))
            x["papel"] = primeiro[x["papel"]]
    com_video = {x["cena"] for x in saida if x["cena"] and x["papel"] == "clipe"}
    for x in saida:                                     # 12.png e 12.mp4 juntos: vale o video, e a imagem fica guardada na cena
        x["reserva"] = x["cena"] in com_video and x["papel"] not in ("clipe", "gravacao")
    return sorted(saida, key=lambda x: x["papel"] == "clipe")      # o ultimo a chegar decide o tipo da cena


def guardar_envio(arquivo):
    fd, nome = tempfile.mkstemp(dir=TMP, suffix=Path(midia.nome_original(arquivo.filename)).suffix[:8])
    with os.fdopen(fd, "wb") as f:
        shutil.copyfileobj(arquivo.file, f, 1 << 20)
        if f.tell() == 0:
            Path(nome).unlink()
            raise Erro("O arquivo chegou vazio. Tente enviar de novo.")
    return Path(nome)


@app.get("/api/historias/{hid}/midia/{arq}")
def ver_midia(hid: str, arq: str):
    if not re.fullmatch(r"[0-9a-f]{10}\.[a-z0-9]{2,5}(\.mini\.webp|\.recorte\.png)?", arq):
        raise NaoAchei("Arquivo não encontrado.")
    return entregar(banco.pasta(hid) / "midia" / arq, "private, max-age=31536000, immutable")


def entregar(p, cache="private, no-cache", nome=None):
    if not Path(p).is_file():
        raise NaoAchei("Arquivo não encontrado.")
    return FileResponse(p, headers={"Cache-Control": cache}, filename=nome)


# ---------------------------------------------------------------- gerar e baixar

@app.post("/api/historias/{hid}/gerar")
def gerar(hid: str, d: dict = Body(...), quem: dict = Depends(eu)):
    h, tipo = banco.ler(hid), d.get("tipo")
    if tipo not in ("previa", "final", "medida"):
        raise Erro("Escolha prévia ou vídeo final.")
    if not h["cenas"]:
        raise Erro("O roteiro está vazio. Escreva pelo menos uma linha.")
    if tipo == "final":
        faltas = [f"{n} ({banco.falta(c)})" for n, c in enumerate(h["cenas"], 1) if banco.falta(c)]
        if faltas:
            raise Erro(f"Falta completar {'a cena' if len(faltas) == 1 else 'as cenas'} {', '.join(faltas[:5])}"
                       + (f" e mais {len(faltas) - 5}." if len(faltas) > 5 else "."))
    fila.pedir(tipo, hid, rev=h["rev"], dono=quem["id"])
    return {"trabalhos": fila.ver(hid)}


@app.get("/api/historias/{hid}/trabalhos")
def trabalhos(hid: str):
    h = banco.ler(hid)
    return {"trabalhos": fila.ver(hid), "saidas": saidas(h), "rev": h["rev"],
            "recortados": [f["arq"] for c in h["cenas"] for f in c["personagens"] if midia.recorte_de(banco.pasta(hid) / "midia", f).exists()]}


@app.delete("/api/trabalhos/{tid}")
def cancelar(tid: str, quem: dict = Depends(eu)):
    hid = fila.historia_de(tid)
    if hid and banco.ler(hid).get("dono") == quem["id"]:
        fila.cancelar(tid)
    return {"ok": True}


def nome_do_video(hid):
    return re.sub(r"[^\w -]", "", banco.ler(hid)["titulo"]).strip()[:60] or "video"


@app.get("/api/historias/{hid}/{tipo}.mp4")
def baixar(hid: str, tipo: str, baixar: int = 0):
    if tipo not in ("previa", "final"):
        raise NaoAchei("Arquivo não encontrado.")
    nome = nome_do_video(hid)
    return entregar(banco.pasta(hid) / "saida" / f"{tipo}.mp4", nome=f"{nome}{' (previa)' if tipo == 'previa' else ''}.mp4" if baixar else None)


# ---------------------------------------------------------------- vozes

@app.get("/api/vozes")
def lista_de_vozes():
    return {"vozes": voz.vozes(), "efeitos": equalizador.para_tela(), "movimentos": MOVIMENTOS, "cores": {k: "#%02x%02x%02x" % v for k, v in CORES.items()},
            "versao": VERSAO}


@app.post("/api/vozes/amostra")
def amostra(d: dict = Body(...)):
    v = banco._voz(d)
    texto = " ".join(str(d.get("texto") or "Naquela tarde, a estrada estava vazia e o vento levantava poeira.").split())[:200]
    pedido = json.dumps({**v, "falado": texto.split()}, ensure_ascii=False, sort_keys=True)
    arq = AMOSTRAS / (hashlib.sha256((voz.MUDANCA + voz.MUDANCA_LOCAL + pedido).encode()).hexdigest()[:20] + ".mp3")
    if not arq.exists():
        r = subprocess.run([sys.executable, "-m", "crecrole.trabalho", "amostra", pedido, str(arq)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, timeout=900)
        fim = json.loads(r.stdout.decode().strip().split("\n")[-1] or "{}")
        if not arq.exists():
            raise Erro(fim.get("erro") or "Não consegui gerar a amostra dessa voz.")
        for velho in sorted(AMOSTRAS.glob("*.mp3"), key=lambda p: p.stat().st_mtime)[:-60]:
            velho.unlink(missing_ok=True)
    return {"url": f"api/amostras/{arq.name}"}


@app.get("/api/amostras/{nome}")
def ouvir_amostra(nome: str):
    if not re.fullmatch(r"[0-9a-f]{20}\.mp3", nome):
        raise NaoAchei("Arquivo não encontrado.")
    return entregar(AMOSTRAS / nome, "private, max-age=86400")


# ---------------------------------------------------------------- sons e musicas: sao de todos; quem enviou ou o administrador apaga

def pode_tirar(quem, dono):
    return quem["papel"] == "admin" or (dono is not None and dono == quem["id"])


@app.get("/api/sons")
def lista_de_sons(quem: dict = Depends(eu)):
    return [{**s, "tira": not s["basico"] and pode_tirar(quem, contas.dono_do_som(s["nome"]))} for s in som.lista()]


@app.post("/api/sons")
def enviar_som(nome: str = "", arquivo: UploadFile = File(...), quem: dict = Depends(eu)):
    n = re.sub(r"[^\w -]|_", " ", (nome or Path(midia.nome_original(arquivo.filename)).stem).lower())
    n = re.sub(r"\s+", " ", n).strip()[:40].strip(" -")
    if not simples(n):
        raise Erro("Dê um nome ao som, com letras ou números.")
    ja = som.sons().get(simples(n))
    if ja and not pode_tirar(quem, contas.dono_do_som(n) if ja.parent == SONS else None):
        raise Erro(f"Já existe um som chamado “{n}”, usado por todos. Escolha outro nome.")
    tmp = guardar_envio(arquivo)
    novo = Path(tempfile.mkdtemp(dir=TMP))
    try:
        f = midia.receber_som(tmp, arquivo.filename, novo)
        origem = novo / f["arq"]
        ext = origem.suffix if origem.suffix in som.EXTENSOES else ".mp3"
        if ext != origem.suffix:
            from .ferramentas import rodar
            rodar(["-i", origem, "-vn", "-c:a", "libmp3lame", "-q:a", 3, origem.with_suffix(".mp3")])
            origem.unlink()
            origem = origem.with_suffix(".mp3")
        for velho in SONS.iterdir():
            if velho.is_file() and simples(velho.stem) == simples(n):
                velho.unlink()
        origem.replace(SONS / (n + ext))
        contas.marcar_som(n, quem["id"])
    finally:
        tmp.unlink(missing_ok=True)
        shutil.rmtree(novo, ignore_errors=True)
    return lista_de_sons(quem)


@app.delete("/api/sons/{nome}")
def tirar_som(nome: str, quem: dict = Depends(eu)):
    p = som.sons().get(simples(nome))
    if not p or p.parent != SONS:
        raise Erro("Esse som é básico ou já não existe mais.")
    if not pode_tirar(quem, contas.dono_do_som(nome)):
        raise contas.Fora("Só quem enviou este som ou o administrador pode apagar.")
    p.unlink()
    contas.marcar_som(nome, None)
    return lista_de_sons(quem)


@app.get("/api/sons/{nome}/ouvir")
def ouvir_som(nome: str):
    p = som.sons().get(simples(nome))
    if not p:
        raise NaoAchei("Som não encontrado.")
    return entregar(p)


def _musicas():
    d = ler_json(MUSICAS / "lista.json", {})
    return {k: v for k, v in d.items() if (MUSICAS / k).exists()}


@app.get("/api/musicas")
def lista_de_musicas(quem: dict = Depends(eu)):
    return sorted(({"arq": k, "nome": v["nome"], "dur": v["dur"], "tira": pode_tirar(quem, v.get("dono"))} for k, v in _musicas().items()),
                  key=lambda m: m["nome"].lower())


@app.post("/api/musicas")
def enviar_musica(arquivo: UploadFile = File(...), quem: dict = Depends(eu)):
    tmp = guardar_envio(arquivo)
    try:
        f = midia.receber_som(tmp, arquivo.filename, MUSICAS)
    finally:
        tmp.unlink(missing_ok=True)
    with banco.trava:
        gravar_json(MUSICAS / "lista.json", {**_musicas(), f["arq"]: {"nome": Path(f["nome"]).stem, "dur": f["dur"], "dono": quem["id"]}})
    return {"nova": f["arq"], "musicas": lista_de_musicas(quem)}


@app.delete("/api/musicas/{arq}")
def tirar_musica(arq: str, quem: dict = Depends(eu)):
    with banco.trava:
        d = _musicas()
        if arq not in d:
            raise NaoAchei("Essa música já não existe mais.")
        if not pode_tirar(quem, d.pop(arq).get("dono")):
            raise contas.Fora("Só quem enviou esta música ou o administrador pode apagar.")
        midia.apagar(MUSICAS, arq)
        gravar_json(MUSICAS / "lista.json", d)
    return lista_de_musicas(quem)


@app.get("/api/musicas/{arq}/ouvir")
def ouvir_musica(arq: str):
    if arq not in _musicas():
        raise NaoAchei("Música não encontrada.")
    return entregar(MUSICAS / arq)


# ---------------------------------------------------------------- copia de seguranca: cada um guarda e recupera so as suas historias

@app.get("/api/copia")
def ver_copias(quem: dict = Depends(eu)):
    return {**copia.situacao(quem["id"]), "guardadas": copia.guardadas(quem["id"])}


@app.get("/api/copia.zip")
def baixar_copia(quem: dict = Depends(eu)):
    return StreamingResponse(copia.baixar(quem["id"]), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="crecrole {time.strftime("%Y-%m-%d")}.zip"', "Cache-Control": "no-store"})


@app.post("/api/copia/recuperar")
def recuperar_copia(d: dict = Body(...), quem: dict = Depends(eu)):
    h = copia.recuperar(str(d.get("dia")), str(d.get("id")), quem["id"])
    recortar_o_que_falta(h, quem)
    return {"id": h["id"], "titulo": h["titulo"]}


@app.post("/api/copia/abrir")
def abrir_copia(arquivo: UploadFile = File(...), quem: dict = Depends(eu)):
    feitas, falhas = copia.abrir(arquivo.file, quem["id"])
    for h in feitas:
        recortar_o_que_falta(h, quem)
    return {"feitas": [h["titulo"] for h in feitas], "falhas": falhas}


def recortar_o_que_falta(h, quem):
    for c in h["cenas"]:
        for f in c["personagens"]:
            if not midia.recorte_de(banco.pasta(h["id"]) / "midia", f).exists():
                fila.pedir("recorte", h["id"], [f["arq"]], dono=quem["id"])


# ---------------------------------------------------------------- pagina

@app.get("/health")
def saude():
    livre = shutil.disk_usage(DADOS).free
    return {"ok": True, "versao": VERSAO, "livre_gb": round(livre / 1e9, 1)}


@app.get("/")
def pagina():
    html = (ESTATICO / "index.html").read_text(encoding="utf-8").replace("@VERSAO@", VERSAO)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


app.mount("/s", StaticFiles(directory=ESTATICO), name="estatico")

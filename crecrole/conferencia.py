"""Confere a historia antes de gerar: le o roteiro, os tempos e as imagens e aponta o que fere o checklist de retencao.

    conferir(h) -> {"medida", "itens": [...], "sem_imagem", "perguntas": [...]}
    item = {"id", "nivel": "arrume" | "olhe" | "certo", "titulo", "texto", "onde": [...], "ir", "conserto"}
    onde = [{"cena", "id", "linha", "nota"}]: os lugares para tocar e ir ate la

"arrume" e o que tira dinheiro, nao funciona ou estraga a cena; "olhe" e conselho, e pode ser de proposito.
O que so uma pessoa sabe julgar vira pergunta, com o trecho da historia ao lado para responder.
"""
import traceback

from . import banco, plano, som, voz
from .config import MINIMOS
from .movimento import quando_trocar
from .roteiro import letras, tempo_de_fala

ABERTURA, ABERTURA_MAX = 3.2, 4.0            # segundos da primeira cena: alvo e limite. So no video curto
ALVO_MAX, SHORTS_MAX = 80, 180               # alvo do Igor (61 a 80 s) e o maximo do YouTube Shorts
LENTO, CONGELA = 1.15, 1.6                   # clipe curto fica lento ate 1,6 vez; dai em diante congela (cena.Clipe)
# parada e mexendo = segundos que uma imagem aguenta, com a camera parada e andando
# sons (de, ate), pausas e tremores = quantos cabem em 75 segundos. fala = palavras. comeco = onde a pessoa decide se fica
# Os numeros do video longo sao sugestao nossa: o checklist do Igor foi feito para o curto
LIMITES = {"vertical": {"parada": 4.05, "mexendo": 5.5, "sons": (4, 7), "pausas": 2, "tremores": 2, "fala": 8, "comeco": 10},
           "horizontal": {"parada": 6, "mexendo": 10, "sons": (1, 7), "pausas": 2, "tremores": 2, "fala": 16, "comeco": 30}}
FUNDO = -4                                   # dB: som de ambiente, feito para passar de uma cena para outra
LARGURA_MIN = 720


def conferir(h):
    """A conferencia vai junto com a historia: um erro aqui nunca pode impedir a historia de abrir."""
    try:
        return _conferir(h)
    except Exception:                        # noqa: BLE001
        traceback.print_exc()
        return {"falhou": True}


def _conferir(h):
    r = banco.ler_roteiro(h)
    lidas = r["cenas"]
    if not lidas or len(lidas) != len(h["cenas"]):
        return None
    cache, pedidos = banco.pasta(h["id"]) / "cache" / "voz", plano.pedidos_de_voz(h, lidas)
    prontos = {p["chave"]: voz.pronta(cache, p) for itens in pedidos for p, _ in itens}
    chutes = {p["chave"]: _chute(p, c) for c, itens in zip(h["cenas"], pedidos) for p, _ in itens if not prontos[p["chave"]]}
    cenas, dur, _ = plano.linha_do_tempo(lidas, pedidos, cache, pronta=lambda _, p: prontos[p["chave"]] or chutes[p["chave"]])
    H = _Historia(h, r, lidas, cenas, dur, not chutes)
    return {"medida": H.medida, "itens": [i for regra in REGRAS for i in [regra(H)] if i], "perguntas": _perguntas(H),
            "sem_imagem": sum(1 for c in h["cenas"] if banco.falta(c))}


def _chute(p, c):
    """Fala que ainda nao tem voz: tempo parecido com o de verdade, palavras divididas pelo tamanho."""
    ps = p["falado"]
    dur = c["gravacao"]["dur"] if p["tipo"] == "gravacao" and c["gravacao"] else tempo_de_fala(ps)
    pesos = [len(letras(x)) + 2 for x in ps]
    t, palavras = 0.0, []
    for q in pesos:
        palavras.append([round(t, 3), round(t + dur * q / sum(pesos) * 0.9, 3)])
        t += dur * q / sum(pesos)
    return {"wav": "", "dur": round(dur, 3), "nota": 0.0, "palavras": palavras}


class _Historia:
    def __init__(self, h, r, lidas, cenas, dur, medida):
        self.h, self.r, self.lidas, self.cenas, self.dur, self.medida = h, r, lidas, cenas, dur, medida
        self.deitada = banco.tela_de(h) == "horizontal"
        self.minimo, self.limites = MINIMOS[banco.tela_de(h)], LIMITES[banco.tela_de(h)]
        self.vezes = max(1.0, dur / 75) if self.deitada else 1.0        # no video longo, pausas e tremores crescem com a duracao
        self.palavras = sum(len(f["palavras"]) for c in lidas for f in c["falas"])
        self.sons = som.sons(apelidos=True)
        self.toques = []                     # [(inicio, fim, nome, cena, ficha)], so os sons que existem
        for n, x in enumerate(cenas):
            for nome, a in x["efeitos"]:
                if nome in self.sons:
                    p = self.sons[nome]
                    self.toques.append((a, a + som.segundos(p), som.rotulo(nome, p), n, som.ficha(p)))
        self.toques.sort(key=lambda t: t[0])

    def aqui(self, n, nota="", fala=None):
        """Um lugar da historia. n = indice da cena."""
        return {"cena": n + 1, "id": self.h["cenas"][n]["id"], "linha": (fala or self.lidas[n]["falas"][0])["linha"], "nota": nota}

    def cerca(self):
        return "" if self.medida else "cerca de "


def _item(id, nivel, titulo, texto="", onde=(), ir="roteiro", conserto=None):
    return {"id": id, "nivel": nivel, "titulo": titulo, "texto": texto, "onde": list(onde), "ir": ir, "conserto": conserto}


def seg(x, casas=1):
    if x >= 120:
        return f"{round(x) // 60} min" + (f" {round(x) % 60} s" if round(x) % 60 else "")
    return f"{x:.{casas}f}".replace(".", ",") + " s"


# ---------------------------------------------------------------- roteiro e tempo

def abertura(H):
    if H.deitada:
        return None
    d = H.cenas[0]["dur"]
    if d <= ABERTURA:
        return _item("abertura", "certo", f"A abertura dura {H.cerca()}{seg(d)}")
    return _item("abertura", "arrume" if d > ABERTURA_MAX else "olhe", f"A abertura dura {H.cerca()}{seg(d)}",
                 "O alvo é até 3 segundos, uma frase de 7 a 9 palavras. Trocar ponto por vírgula também encurta.", [H.aqui(0)])


def duracao(H):
    d, p = H.dur, f"{H.palavras} palavras"
    if H.deitada:
        if d >= H.minimo:
            return _item("duracao", "certo", f"O vídeo tem {H.cerca()}{seg(d)}, {p}: já aceita anúncio no meio")
        falta = max(1, H.minimo - d)
        return _item("duracao", "arrume", f"O vídeo tem {H.cerca()}{seg(d)}",
                     f"O YouTube só deixa pôr anúncio no meio a partir de 8 minutos. Faltam {seg(falta, 0)}, umas {round(falta * 2.5 / 10 + 0.5) * 10} palavras.")
    if d < H.minimo:
        falta = H.minimo - d
        return _item("duracao", "arrume", f"O vídeo tem {H.cerca()}{seg(d)}",
                     f"O TikTok só paga acima de 1 minuto. Faltam {seg(max(1, falta), 0)}, umas {max(3, round(falta * 2.5))} palavras. Acrescente uma complicação, não uma descrição.")
    if d > SHORTS_MAX:
        return _item("duracao", "arrume", f"O vídeo tem {H.cerca()}{seg(d, 0)}", "O YouTube só aceita Shorts de até 3 minutos.")
    if d > ALVO_MAX:
        return _item("duracao", "olhe", f"O vídeo tem {H.cerca()}{seg(d, 0)}, {p}", "O alvo é de 61 a 80 segundos. Mais que isso só vale com uma virada a mais.")
    return _item("duracao", "certo", f"O vídeo tem {H.cerca()}{seg(d)}, {p}")


def ignorado(H):
    if H.r["avisos"]:
        return _item("ignorado", "arrume", "O programa pulou uma parte do roteiro", "",
                     [{"cena": None, "id": None, "linha": a["linha"], "nota": a["texto"]} for a in H.r["avisos"]])
    return None


def poses(H):
    ruins = []
    for n, (c, lida) in enumerate(zip(H.h["cenas"], H.lidas)):
        boas, dita = 0, False
        for f in lida["falas"]:
            for tipo, _, p in f["marcas"]:
                if tipo == "pose" and 0 < p < len(f["palavras"]):
                    boas += 1
                elif tipo == "pose" and not dita:
                    dita = True
                    ruins.append(H.aqui(n, "no começo da fala ela não faz nada" if p == 0 else "no fim da linha ela não faz nada", f))
        quantas = _imagens(c)
        if quantas is None or c["ajustes"]["repetir"] or not boas or boas == quantas - 1:
            continue
        ruins.append(H.aqui(n, "só há uma imagem para mostrar" if quantas == 1 else
                            f"{quantas} imagens e {boas} [pose]: " + ("a marca é ignorada e o tempo é dividido por igual" if boas < quantas - 1 else "sobra marca")))
    if ruins:
        return _item("pose", "arrume", "[pose] que não funciona", "Ponha a marca no meio da linha, antes da palavra em que a imagem muda. São sempre uma a menos que as imagens.", ruins)
    if any(t == "pose" for lida in H.lidas for f in lida["falas"] for t, _, _ in f["marcas"]):
        return _item("pose", "certo", "Todo [pose] está no lugar")
    return None


def _imagens(c):
    """Quantas imagens se revezam na cena, ou None se nao da para saber ou se e clipe."""
    tipo = banco.tipo_de(c)
    if tipo == "camadas":
        return len(c["personagens"]) or None
    if tipo == "clipe" or not c["imagens"]:
        return None
    return len(c["imagens"]) if tipo == "poses" else 1


# ---------------------------------------------------------------- imagem

def parada(H):
    graves, leves = [], []
    for n, (c, x) in enumerate(zip(H.h["cenas"], H.cenas)):
        a, tipo = c["ajustes"], banco.tipo_de(c)
        if tipo == "clipe" and c["clipe"] or a["repetir"] or tipo == "camadas" and c["personagens"] and a["mov"] != "respira":
            continue
        quantas = _imagens(c)
        cortes = [0.0, *quando_trocar(quantas or 1 + len(x["trocas"]), x["dur"], x["trocas"]), x["dur"]]
        maior = max(b - a for a, b in zip(cortes, cortes[1:]))
        if quantas and a["camera"] == "parada" and maior > H.limites["parada"]:
            graves.append(H.aqui(n, f"{seg(maior)} sem nada mudar"))
        elif maior > H.limites["mexendo"]:
            leves.append(H.aqui(n, f"{seg(maior)} na mesma imagem"))
    if graves:
        return _item("parada", "arrume", f"Imagem parada por mais de {int(H.limites['parada'])} segundos", "Dê movimento à câmera, ponha outra imagem com [pose] ou divida a frase em duas cenas.", sorted(graves + leves, key=lambda o: o["cena"]), "cenas")
    if leves:
        return _item("parada", "olhe", "A mesma imagem por muito tempo", f"Passou de {seg(H.limites['mexendo']).replace(',0', '')}. Outra imagem com [pose], ou duas cenas, segura melhor.", leves, "cenas")
    return _item("parada", "certo", "Nenhuma imagem fica tempo demais na tela")


def clipes(H):
    congela, lento, algum = [], [], False
    for n, (c, x) in enumerate(zip(H.h["cenas"], H.cenas)):
        if banco.tipo_de(c) != "clipe" or not c["clipe"]:
            continue
        algum, tem = True, max(0.5, c["clipe"]["dur"] - c["ajustes"]["inicio"])
        if x["dur"] > tem * CONGELA + 0.05:
            congela.append(H.aqui(n, f"o vídeo tem {seg(tem)} e a cena {seg(x['dur'])}: os últimos {seg(x['dur'] - tem * CONGELA)} ficam congelados"))
        elif x["dur"] > tem * LENTO:
            lento.append(H.aqui(n, f"o vídeo tem {seg(tem)} e a cena {seg(x['dur'])}"))
    if congela:
        return _item("clipe", "arrume", "Vídeo mais curto que a cena", "Encurte a frase, ou troque o vídeo por imagens.", sorted(congela + lento, key=lambda o: o["cena"]), "cenas")
    if lento:
        return _item("clipe", "olhe", "Vídeo passando em câmera lenta", "Ele é esticado para caber na cena. Veja na prévia se fica estranho.", lento, "cenas")
    return _item("clipe", "certo", "Os vídeos cabem no tempo das cenas") if algum else None


def tamanho(H):
    onde, algum = [], False
    for n, c in enumerate(H.h["cenas"]):
        for f in ((c["clipe"],) if banco.tipo_de(c) == "clipe" else (*c["imagens"], c["fundo"])):
            if not f:
                continue
            w, h = (f["h"], f["w"]) if H.deitada else (f["w"], f["h"])        # w = o lado menor da tela
            algum, usa = True, min(w, h * 9 / 16)
            if w >= h:
                onde.append(H.aqui(n, f"está {'em pé' if f['h'] > f['w'] else 'quadrada' if f['h'] == f['w'] else 'deitada'}: só aparecem {round(100 * usa / w)}% da {'altura' if H.deitada else 'largura'}"))
            elif usa < LARGURA_MIN:
                onde.append(H.aqui(n, f"é pequena ({f['w']} × {f['h']}) e pode sair borrada"))
            else:
                continue
            break
    if onde:
        tela, proporcao, lado = ("horizontal", "16:9", "altura") if H.deitada else ("em pé", "9:16", "largura")
        return _item("tamanho", "olhe", f"Imagem que não combina com a tela {tela}", f"O melhor é gerar em {proporcao}, com pelo menos 720 de {lado}.", onde, "cenas")
    return _item("tamanho", "certo", f"As imagens têm tamanho bom para a tela {'horizontal' if H.deitada else 'em pé'}") if algum else None


# ---------------------------------------------------------------- som

def som_que_nao_existe(H):
    onde = []
    for n, lida in enumerate(H.lidas):
        for f in lida["falas"]:
            for tipo, valor, _ in f["marcas"]:
                if tipo == "som" and valor not in H.sons:
                    quase = som.parecido(valor, H.sons)
                    onde.append(H.aqui(n, f"“{valor}”" + (f". Quis dizer “{quase}”?" if quase else ""), f))
    if onde:
        return _item("som_nome", "arrume", "Som que não existe", "O vídeo sairia sem ele.", onde)
    return _item("som_nome", "certo", "Todos os sons existem") if H.toques else None


def som_que_passa(H):
    passa, junto = [], []
    for i, (a, b, nome, n, f) in enumerate(H.toques):
        if f.get("volume", 0) <= FUNDO:
            continue
        fim = H.cenas[n]["ini"] + H.cenas[n]["dur"]
        if n + 1 < len(H.cenas) and min(b, H.dur) - fim > 1:
            passa.append(H.aqui(n, f"{nome} continua por mais {seg(min(b, H.dur) - fim)}"))
        for a2, _, nome2, n2, f2 in H.toques[i + 1:]:
            if nome2 != nome and f2.get("volume", 0) > FUNDO and b - a2 > 0.5:
                junto.append(H.aqui(n2, f"{nome} e {nome2} ao mesmo tempo"))
                break
    if passa or junto:
        return _item("som_passa", "olhe", "Som em cima de outro ou da cena seguinte", "Pode ser de propósito. Ouça a prévia e, se embolar, troque por um som mais curto.", sorted(junto + passa, key=lambda o: o["cena"]))
    return _item("som_passa", "certo", "Nenhum som invade a cena seguinte") if H.toques else None


def quantos_sons(H):
    vezes = len({(n, nome) for _, _, nome, n, _ in H.toques})
    menos, mais = (max(1, round(x * H.dur / 75)) for x in H.limites["sons"])
    diz = "1 som" if vezes == 1 else f"{vezes} sons" if vezes else "nenhum som"
    if menos <= vezes <= mais and any(n == 0 for *_, n, _ in H.toques):
        return _item("sons", "certo", f"São {diz}, e a abertura tem um" if vezes > 1 else f"A história tem {diz}, na abertura")
    if menos <= vezes <= mais:
        return _item("sons", "olhe", "A abertura está sem som", "Um som da própria cena junto da primeira palavra ajuda a prender.", [H.aqui(0)])
    return _item("sons", "olhe", f"A história tem {diz}", f"Neste tamanho, de {menos} a {mais} costuma ser o bom. " + (
        "Tire os que não ajudam a entender a cena." if vezes > mais else "Um som pode mostrar o que a imagem não mostra."))


def musica(H):
    if H.h["musica"].get("arq"):
        return _item("musica", "olhe", "A história tem música", "Se alguém reivindicar a música, pode ficar com o dinheiro do vídeo ou bloquear. Use só música que você pode usar." if H.deitada else
                     "Se alguém reivindicar a música, o YouTube bloqueia Shorts com mais de 1 minuto. Na dúvida, publique sem.", ir="som")
    return _item("musica", "certo", "Sem música, sem risco de bloqueio")


# ---------------------------------------------------------------- ritmo, vozes e legenda

def pausas(H):
    todas = [(n, a, q) for n, x in enumerate(H.cenas) for a, q in x["pausas"]]
    if not todas:
        return None
    ult = len(H.cenas) - 1
    fim = H.cenas[ult]["ini"] + H.cenas[ult]["palavras"][-1][1]
    onde = [H.aqui(n, "antes dos 10 segundos" if a < 10 else "depois da última palavra: o vídeo já termina com 0,9 s de folga") for n, a, _ in todas if a < 10 or n == ult and a > fim]
    if onde:
        return _item("pausa", "olhe", "Pausa em lugar ruim", "Nos primeiros 10 segundos e no fim, silêncio faz a pessoa sair.", onde)
    if len(todas) > round(H.limites["pausas"] * H.vezes):
        return _item("pausa", "olhe", f"São {len(todas)} pausas", f"{round(H.limites['pausas'] * H.vezes)} já bastam: guarde para antes da revelação.", [H.aqui(n, seg(q)) for n, _, q in todas])
    return _item("pausa", "certo", "As pausas estão em bom lugar" if len(todas) > 1 else "A pausa está em bom lugar")


def tremor(H):
    onde = [H.aqui(n) for n, x in enumerate(H.cenas) if x["tremores"]]
    if len(onde) > round(H.limites["tremores"] * H.vezes):
        return _item("tremor", "olhe", f"A câmera treme em {len(onde)} cenas", f"Em mais de {round(H.limites['tremores'] * H.vezes)}, perde a força.", onde)
    return _item("tremor", "certo", "O tremor aparece pouco, como deve ser") if onde else None


def _parecidas(x, y):
    efeito = [v.get("eq", {}).get("efeito") for v in (x, y)]
    return x["voz"] == y["voz"] and abs(x["tom"] - y["tom"]) < 2 and efeito[0] == efeito[1]


def vozes(H):
    v = H.h["voz"]
    if H.r["sugestoes"]:
        nomes = [f"“{x}”" for x in H.r["sugestoes"]]
        return _item("vozes", "arrume", "Nome que vai ser lido em voz alta",
                     f"{_e(nomes)} não {'está' if len(nomes) == 1 else 'estão'} nos personagens. Crie {'o personagem' if len(nomes) == 1 else 'os personagens'} no Roteiro, ou diga que é narração.")
    quem = list(dict.fromkeys(f["quem"] for c in H.lidas for f in c["falas"] if f["quem"]))
    if v["modo"] == "gravacao":
        onde = [H.aqui(n) for n, c in enumerate(H.h["cenas"]) if not c["gravacao"]]
        return _item("vozes", "olhe", "Cenas sem a sua gravação", "Nelas entram as vozes escolhidas em Voz e som.", onde, "cenas") if onde else _item("vozes", "certo", "Todas as cenas têm a sua gravação")
    if not quem:
        return None
    if v["modo"] == "narrador":
        return _item("vozes", "olhe", f"O narrador lê as falas de {_e(quem)}", "Com “Uma voz por personagem”, fica mais fácil saber quem fala.", ir="som")
    todos = [("o narrador", v["narrador"]), *((q, v["personagens"][q]) for q in quem if q in v["personagens"])]
    iguais = [f"{a} e {b}" for i, (a, x) in enumerate(todos) for b, y in todos[i + 1:] if _parecidas(x, y)]
    if iguais:
        return _item("vozes", "olhe", "Vozes quase iguais", f"{'; '.join(iguais)[:1].upper()}{'; '.join(iguais)[1:]}. Troque a voz, afaste o tom ou ponha um efeito em um deles.", ir="som")
    return _item("vozes", "certo", "Cada personagem tem a sua voz")


def falas(H):
    ditas = [(n, f) for n, c in enumerate(H.lidas) for f in c["falas"] if f["quem"]]
    onde = [H.aqui(n, f"{f['quem']}, {len(f['palavras'])} palavras", f) for n, f in ditas if len(f["palavras"]) > H.limites["fala"]]
    if onde:
        return _item("falas", "olhe", "Fala comprida", f"Até {H.limites['fala']} palavras, soa como gente falando. Mais que isso, parece explicação.", onde)
    return _item("falas", "certo", "As falas são curtas") if ditas else None


def legenda(H):
    g = H.h["legenda"]
    if H.deitada:
        if g["ligada"] and g["posicao"] == "meio":
            return _item("legenda", "olhe", "A legenda está no meio da tela", "No vídeo horizontal ela cobre a imagem. Embaixo não há botão nenhum.", ir="som", conserto="legenda")
        return _item("legenda", "certo", "A legenda está ligada, embaixo" if g["ligada"] else "A legenda está desligada, e o YouTube gera a dele")
    if not g["ligada"]:
        return _item("legenda", "arrume", "A legenda está desligada", "Muita gente assiste sem som. Ligue, no meio da tela.", ir="som", conserto="legenda")
    if g["posicao"] != "meio":
        return _item("legenda", "arrume", "A legenda está embaixo", "Os botões das redes cobrem essa parte da tela.", ir="som", conserto="legenda")
    return _item("legenda", "certo", "A legenda está ligada, no meio")


REGRAS = (duracao, abertura, ignorado, vozes, poses, parada, clipes, legenda, som_que_nao_existe, som_que_passa, quantos_sons, pausas, falas, tremor, tamanho, musica)


# ---------------------------------------------------------------- o que so uma pessoa julga

def _perguntas(H):
    ate = [(w, x["ini"] + a) for x in H.cenas for w, a, _, _ in x["palavras"]]
    dez = " ".join(w for w, t in ate if t < H.limites["comeco"])
    corta = len(dez) < len(" ".join(w for w, _ in ate))
    return [{"pergunta": "Congele o primeiro segundo, sem som: dá para dizer o que está errado ali?", "trecho": H.lidas[0]["texto"]},
            {"pergunta": f"Aos {H.limites['comeco']} segundos, dá para completar “se falhar, perde…”?", "trecho": dez.rstrip(".,;:!") + "…" if corta else dez},
            *([{"pergunta": "A última frase responde à primeira?", "trecho": f"{H.lidas[0]['texto']} … {H.lidas[-1]['texto']}"}] if len(H.lidas) > 1 else []),
            {"pergunta": "A cada minuto, acontece alguma coisa nova?" if H.deitada else "Sem som, a história ainda se entende?", "trecho": ""}]


def _e(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " e " + xs[-1]



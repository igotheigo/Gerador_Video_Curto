"""Le o roteiro: uma linha por cena, falas de personagens e marcacoes entre colchetes.

    A primeira flecha rasgou a lona. [tremor] [som: flecha]
    Guarda: Abra o portao, forasteiro! [som: trombeta]
    + Arqueiro: Portão?

- Linha nova = cena nova. Linha comecando com "+" continua a cena anterior (mesma imagem, outra fala).
- "Nome:" so vira personagem se o nome estiver na lista de personagens da historia. Sem isso,
  "Todo mundo sabe: ..." seria lido como se "Todo mundo sabe" fosse alguem falando.
- Marcacao no FIM da linha vale desde o comeco da cena; no MEIO vale a partir daquela palavra.
- Linha comecando com "#" e um lembrete seu: nao entra no video.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from .config import MAX_CENAS

RE_MARCA = re.compile(r"\[([^\[\]\n]{1,80})\]")
RE_QUEM = re.compile(r"^\s*([^:\[\]\"\u201c\u201d.!?,;]{1,40}?)\s*:\s+(\S.*)$")
FORCAS = {"leve": 0.5, "fraco": 0.5, "medio": 1.0, "normal": 1.0, "forte": 1.8}


def simples(s):
    """minusculas, sem acento e com espacos simples: para comparar nomes."""
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s).strip().lower()


def letras(s):
    """so letras e numeros, sem acento: para casar palavras."""
    return "".join(c for c in simples(s) if c.isalnum())


def _numero(s, padrao):
    m = re.search(r"\d+(?:[.,]\d+)?", s or "")
    return float(m.group(0).replace(",", ".")) if m else padrao


def _ler_marca(dentro):
    """'som: Flecha' -> ('som', 'flecha'). Devolve (None, motivo) se nao entendeu."""
    t = simples(dentro)
    m = re.match(r"^([a-z]+)\s*[:=]?\s*(.*)$", t)
    if not m:
        return None, "não entendi"
    nome, resto = m.group(1), m.group(2).strip()
    if nome in ("tremor", "treme"):
        if resto and resto not in FORCAS:
            return None, "o tremor pode ser leve, médio ou forte"
        return ("tremor", FORCAS.get(resto, 1.0)), None
    if nome in ("som", "sons", "efeito"):
        if not resto:
            return None, "falta dizer qual som, por exemplo [som: flecha]"
        return ("som", resto), None
    if nome == "pausa":
        return ("pausa", min(5.0, max(0.1, _numero(resto, 0.7)))), None
    if nome == "pose":
        return ("pose", None), None
    return None, "marcação desconhecida"


def _separar(texto):
    """Tira as marcacoes e devolve (palavras, marcas, problemas). marca = (tipo, valor, posicao)."""
    palavras, marcas, problemas = [], [], []
    pos = 0
    for m in RE_MARCA.finditer(texto):
        _juntar(palavras, texto[pos:m.start()])
        marca, erro = _ler_marca(m.group(1))
        if marca:
            marcas.append((marca[0], marca[1], len(palavras)))
        else:
            problemas.append((m.group(0), erro))
        pos = m.end()
    _juntar(palavras, texto[pos:])
    return palavras, marcas, problemas


def _juntar(palavras, trecho):
    solto = ""
    for p in trecho.split():
        if letras(p):
            palavras.append((solto + p) if solto else p)
            solto = ""
        elif palavras:
            palavras[-1] += " " + p      # travessao ou reticencias soltas acompanham a palavra anterior
        else:
            solto += p + " "


def analisar(texto, personagens=(), ignorar=()):
    """Devolve {"cenas": [...], "avisos": [...], "sugestoes": [...]}.

    cena = {"linha", "chave", "texto", "falas": [{"linha", "quem", "palavras", "marcas"}]}
    """
    nomes = {simples(n): n for n in personagens}
    ignorados = {simples(n) for n in ignorar}
    cenas, avisos, sugestoes = [], [], []
    for n, bruta in enumerate((texto or "").replace("\r", "").split("\n"), 1):
        linha = bruta.strip()
        if not linha or linha.startswith("#"):
            continue
        continua = linha.startswith("+")
        if continua:
            linha = linha[1:].strip()
            if not linha:
                continue
        quem, fala = None, linha
        m = RE_QUEM.match(linha)
        if m:
            chave = simples(m.group(1))
            if chave in nomes:
                quem, fala = nomes[chave], m.group(2)
            elif chave not in ignorados and _parece_nome(m.group(1)) and m.group(1).strip() not in sugestoes:
                sugestoes.append(m.group(1).strip())
        palavras, marcas, problemas = _separar(fala)
        for trecho, motivo in problemas:
            avisos.append({"linha": n, "texto": f"{trecho}: {motivo}. Ela foi ignorada."})
        if not palavras:
            if marcas and cenas and continua:
                fim = len(cenas[-1]["falas"][-1]["palavras"])
                cenas[-1]["falas"][-1]["marcas"] += [(t, v, fim) for t, v, _ in marcas]
            else:
                avisos.append({"linha": n, "texto": "Linha sem texto para narrar. Ela foi ignorada."})
            continue
        f = {"linha": n, "quem": quem, "palavras": palavras, "marcas": marcas}
        if continua and cenas:
            cenas[-1]["falas"].append(f)
        else:
            cenas.append({"linha": n, "falas": [f]})
    if len(cenas) > MAX_CENAS:
        avisos.append({"linha": 0, "texto": f"O roteiro tem {len(cenas)} cenas; uso só as primeiras {MAX_CENAS}."})
        cenas = cenas[:MAX_CENAS]
    for c in cenas:
        c["texto"] = " ".join(" ".join(f["palavras"]) for f in c["falas"])
        c["chave"] = " ".join(letras(p) for f in c["falas"] for p in f["palavras"])
    return {"cenas": cenas, "avisos": avisos, "sugestoes": sugestoes}


def _parece_nome(s):
    """'Guarda', 'Dona Rosa', 'Bandido 2' parecem nomes; 'Todo mundo sabe' nao."""
    partes = s.split()
    return 1 <= len(partes) <= 2 and partes[0][:1].isupper() and all(p[:1].isupper() or p.isdigit() for p in partes)


def tempo_de_fala(palavras):
    """Chute de quanto a voz leva, em segundos: silabas, paradas de ponto e de virgula.
    Os numeros sairam de 69 falas da voz do servidor; em outras 19, a soma errou por 1%."""
    silabas = sum(max(1, len(re.findall(r"[aeiou]+", letras(p)))) for p in palavras)
    pontos = sum(p[-1:] in ".!?\u2026" for p in palavras[:-1])
    virgulas = sum(p[-1:] in ",:;" for p in palavras)
    return 0.14 * silabas + 0.47 * pontos + 0.08 * virgulas + 0.47


def duracao_estimada(cena):
    """Quanto a cena deve durar, antes de existir a voz. As folgas entre falas e entre cenas sao as de plano.py."""
    pausas = sum(v for f in cena["falas"] for t, v, _ in f["marcas"] if t == "pausa")
    return round(sum(tempo_de_fala(f["palavras"]) for f in cena["falas"]) + 0.16 * (len(cena["falas"]) - 1) + 0.4 + pausas, 2)


# ---------------------------------------------------------------- manter as imagens quando o texto muda

def casar(antigas, novas):
    """Diz qual cena antiga corresponde a cada cena nova, comparando o texto.

    antigas, novas: listas de chaves (texto simplificado). Devolve lista com o indice antigo ou None.
    Assim, corrigir uma palavra, apagar, incluir ou mudar uma linha de lugar nao troca as imagens das outras.
    """
    saida = [None] * len(novas)
    trechos = []
    for op, a0, a1, b0, b1 in SequenceMatcher(None, antigas, novas, autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(a1 - a0):
                saida[b0 + k] = a0 + k
        elif op == "replace":
            trechos.append((range(a0, a1), range(b0, b1)))
    usados = {i for i in saida if i is not None}
    livres = {}
    for i, chave in enumerate(antigas):            # 1o: linhas identicas que so mudaram de lugar
        if i not in usados:
            livres.setdefault(chave, []).append(i)
    for j, chave in enumerate(novas):
        if saida[j] is None and livres.get(chave):
            saida[j] = livres[chave].pop(0)
            usados.add(saida[j])
    for velhas, atuais in trechos:                 # 2o: linhas reescritas, na ordem, pelas mais parecidas
        _casar_trecho(antigas, novas, [i for i in velhas if i not in usados],
                      [j for j in atuais if saida[j] is None], saida)
    return saida


def _casar_trecho(antigas, novas, velhas, atuais, saida):
    n, m = len(velhas), len(atuais)
    if n == m == 1:
        saida[atuais[0]] = velhas[0]               # uma linha reescrita no mesmo lugar continua a mesma cena
        return
    faixa = max(n, m) if n * m <= 6400 else max(12, 3200 // max(n, m))      # texto longo todo trocado: so compara com quem esta por perto
    nota = [[_parecida(antigas[i], novas[j]) if abs(a * m - b * n) <= faixa * max(n, m) else 0.0 for b, j in enumerate(atuais)] for a, i in enumerate(velhas)]
    melhor = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            par = nota[i - 1][j - 1]
            melhor[i][j] = max(melhor[i - 1][j], melhor[i][j - 1], melhor[i - 1][j - 1] + (par if par >= 0.4 else 0))
    i, j = n, m
    while i and j:
        par = nota[i - 1][j - 1]
        if par >= 0.4 and abs(melhor[i][j] - (melhor[i - 1][j - 1] + par)) < 1e-9:
            saida[atuais[j - 1]] = velhas[i - 1]
            i, j = i - 1, j - 1
        elif melhor[i][j] == melhor[i - 1][j]:
            i -= 1
        else:
            j -= 1


def _parecida(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio()

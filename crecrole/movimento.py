"""Camera, tremor e movimento dos personagens. Tudo em funcao do tempo, sem estado: facil de testar."""
import math

CAMERAS = ("auto", "aproxima", "afasta", "direita", "esquerda", "parada")
MOVIMENTOS = {
    "respira": "Parado, respirando",
    "entra_esquerda": "Entra pela esquerda",
    "entra_direita": "Entra pela direita",
    "corre_direita": "Corre para a direita",
    "corre_esquerda": "Corre para a esquerda",
    "foge_direita": "Foge pela direita",
    "foge_esquerda": "Foge pela esquerda",
    "pula": "Pula",
    "cai": "Cai",
    "aproxima": "Vem para perto",
    "treme": "Treme de medo",
    "voa": "Flutua ou voa",
}


def suave(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def camera(mov, u, larga):
    """Devolve (zoom, foco_x) no instante u (0 a 1). larga = quanto a imagem sobra dos lados (1 = nada)."""
    if mov == "aproxima":
        return 1.0 + 0.16 * u, None
    if mov == "afasta":
        return 1.16 - 0.16 * u, None
    if mov in ("direita", "esquerda"):
        zoom = max(1.0, 1.14 / larga)
        anda = min(1.0, 0.42 / max(1e-6, larga * zoom - 1))      # passeia no maximo 42% da largura da tela
        x = 0.5 + anda * (u - 0.5)
        return zoom * (1 + 0.03 * u), x if mov == "direita" else 1 - x
    return 1.0, None


def escolher_camera(mov, indice, larga):
    if mov in CAMERAS and mov != "auto":
        return mov
    if larga > 1.35:
        return ("direita", "esquerda")[indice % 2]
    return ("aproxima", "afasta")[indice % 2]


def tremor(t, tremores, lado, semente=0):
    """Deslocamento e giro da camera: (dx, dy, graus). tremores = [(inicio, forca, some)]; lado = o menor lado da tela."""
    dx = dy = giro = 0.0
    for inicio, forca, some in tremores:
        if t < inicio:
            continue
        d = t - inicio
        env = 1.5 * math.exp(-d / 0.42) if some else min(1.0, 0.35 + d / 0.2)
        a = 0.0105 * lado * forca * env
        f = semente * 1.7 + inicio
        dx += a * (0.62 * math.sin(2 * math.pi * 8.7 * t + f) + 0.38 * math.sin(2 * math.pi * 13.1 * t + 2.1 * f + 1))
        dy += a * (0.62 * math.sin(2 * math.pi * 7.7 * t + 1.3 * f + 2) + 0.38 * math.sin(2 * math.pi * 12.1 * t + f))
        giro += 0.42 * forca * env * math.sin(2 * math.pi * 5.9 * t + f + 0.5)
    return dx, dy, giro


def folga_tremor(tremores, w, h):
    """Quanto aumentar a imagem para o tremor nunca mostrar a borda."""
    if not tremores:
        return 1.0
    f = sum(forca * (1.5 if some else 1.0) for _, forca, some in tremores)
    desloca = 0.0105 * min(w, h) * f + math.sin(math.radians(0.42 * f)) * max(w, h) / 2
    return 1 + 2 * desloca / min(w, h)


def personagem(mov, t, dur):
    """Pose do personagem: dict com dx, dy (fracao da tela), giro (graus), ex, ey (escala), chao (0 a 1)."""
    p = {"dx": 0.0, "dy": 0.0, "giro": 0.0, "ex": 1.0, "ey": 1.0, "chao": 1.0}
    dur = max(dur, 0.4)
    respiro = math.sin(2 * math.pi * t / 2.4)
    p["ey"] += 0.012 * respiro
    p["ex"] -= 0.005 * respiro
    if mov in ("entra_esquerda", "entra_direita"):
        lado = -1 if mov == "entra_esquerda" else 1
        chega = min(0.75, dur * 0.45)
        u = min(1.0, t / chega)
        resta = (1 - u) ** 3
        p["dx"] = lado * 1.15 * resta
        _passos(p, t, (1 - u) ** 0.5, lado * -1)
    elif mov in ("corre_direita", "corre_esquerda"):
        lado = 1 if mov == "corre_direita" else -1
        p["dx"] = lado * (-0.95 + 1.9 * t / dur)
        _passos(p, t, 1.0, lado)
    elif mov in ("foge_direita", "foge_esquerda"):
        lado = 1 if mov == "foge_direita" else -1
        comeca = min(0.5, dur * 0.2)
        if t < comeca:                                      # toma impulso para o lado contrario
            p["dx"] = -lado * 0.05 * math.sin(math.pi * t / comeca / 2)
            p["giro"] = lado * 4 * t / comeca
        else:
            u = (t - comeca) / max(0.6, dur * 0.62)
            p["dx"] = lado * (-0.05 + 1.3 * u * u + 0.25 * u)
            _passos(p, t, 1.0, lado)
    elif mov == "pula":
        comeca, voo = min(0.45, dur * 0.2), min(0.75, dur * 0.45)
        u = (t - comeca) / voo
        if t < comeca:
            a = suave(t / comeca)
            p["ey"] -= 0.09 * a
            p["ex"] += 0.05 * a
        elif u < 1:
            p["dy"] = -0.17 * 4 * u * (1 - u)
            impulso = math.exp(-u * voo / 0.05)              # sai do agachado para esticado sem solavanco
            p["ey"] += 0.06 * math.cos(math.pi * u) * (1 - impulso) - 0.09 * impulso
            p["ex"] += 0.05 * impulso
            p["chao"] = 1 - 0.65 * 4 * u * (1 - u)
        else:
            q = math.exp(-(t - comeca - voo) / 0.09)
            p["ey"] -= 0.1 * q
            p["ex"] += 0.06 * q
    elif mov == "cai":
        comeca, queda = dur * 0.25, 0.5
        u = (t - comeca) / queda
        if 0 < u < 1:
            p["giro"], p["dy"] = 86 * u * u, 0.02 * u * u
        elif u >= 1:
            d = t - comeca - queda
            p["giro"] = 86 - 5 * math.exp(-d / 0.12) * abs(math.sin(d * 18))
            p["dy"], p["ey"], p["ex"] = 0.02, 1.0, 1.0
        elif u > -0.6:
            p["giro"] = -5 * suave((u + 0.6) / 0.6)
    elif mov == "aproxima":
        e = 0.86 + 0.3 * suave(t / dur)
        p["ex"] *= e
        p["ey"] *= e
    elif mov == "treme":
        p["dx"] = 0.0055 * math.sin(2 * math.pi * 11 * t) + 0.002 * math.sin(2 * math.pi * 17 * t)
        p["giro"] = 0.5 * math.sin(2 * math.pi * 9 * t + 1)
    elif mov == "voa":
        p["dy"] = -0.02 + 0.022 * math.sin(2 * math.pi * t / 1.9)
        p["dx"] = 0.012 * math.sin(2 * math.pi * t / 3.1)
        p["giro"] = 2.2 * math.sin(2 * math.pi * t / 1.9 + 1.1)
        p["chao"] = 0.0
    return p


def _passos(p, t, forca, lado):
    """Corridinha de desenho: sobe e desce e balanca o corpo."""
    fase = 2 * math.pi * 3.1 * t
    pulo = abs(math.sin(fase)) * forca
    p["dy"] -= 0.02 * pulo
    p["giro"] += forca * (lado * 4 + 3.2 * math.sin(fase))
    p["ey"] += 0.03 * (pulo - 0.5) * forca
    p["chao"] = 1 - 0.35 * pulo


def quando_trocar(n, dur, marcas=()):
    """Instantes em que entra cada pose depois da primeira: onde o roteiro marcou, ou em partes iguais."""
    marcas = sorted(m for m in marcas if 0 < m < dur)
    if len(marcas) >= n - 1:
        return marcas[:n - 1]
    return [round(dur * k / n, 3) for k in range(1, n)]


def pose_em(t, n, trocas, repetir=0.0):
    """Qual pose mostrar em t e ha quanto tempo ela entrou."""
    if n <= 1:
        return 0, 9.0
    if repetir:
        k = int(t * repetir + 1e-6)
        return k % n, 9.0
    k = sum(1 for x in trocas if x <= t + 1e-6)
    return min(k, n - 1), t - (trocas[k - 1] if k else -9.0)

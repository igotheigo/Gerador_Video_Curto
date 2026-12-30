"""Percorre a pagina num Chromium do tamanho de um celular: cria a historia, envia arquivos, gera e baixa o video.

    python tests/e2e.py [pasta das fotos]        (precisa de: pip install playwright && playwright install chromium)
Sobe o servidor sozinho, com o Edge TTS de mentira. Os modelos vem de CRECROLE_MODELOS_TESTE.
"""
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests")]
from buffer_falso import CHAVE  # noqa: E402
from conftest import BUFFER  # noqa: E402 - prepara tambem a pasta de dados descartavel
from playwright.sync_api import expect, sync_playwright  # noqa: E402

FOTOS = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
FOTOS.mkdir(exist_ok=True)


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def arquivos():
    import numpy as np
    from PIL import Image, ImageDraw

    from crecrole.ferramentas import gravar_wav, rodar
    d = Path(tempfile.mkdtemp())
    def img(nome, cor, boneco=False, tam=(900, 1600)):
        i = Image.new("RGB", tam, cor)
        if boneco:
            x = ImageDraw.Draw(i)
            x.ellipse((tam[0] * .3, 150, tam[0] * .7, 700), fill=(30, 40, 90))
            x.rectangle((tam[0] * .35, 600, tam[0] * .65, 1500), fill=(140, 60, 30))
        i.save(d / nome)
        return str(d / nome)
    lote = [img("1.png", (240, 200, 90), True, (1600, 900)), img("2 fundo.png", (140, 190, 220)), img("2 personagem.png", (250, 250, 250), True),
            img("3-1.png", (90, 160, 90), True), img("3-2.png", (200, 90, 90), True)]
    rodar(["-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=3", "-f", "lavfi", "-i", "sine=500:d=3", "-pix_fmt", "yuv420p", d / "04.mp4"])
    t = np.arange(48000 * 4) / 48000
    gravar_wav(d / "baiao.wav", .3 * np.sin(2 * np.pi * 220 * t))
    gravar_wav(d / "porta.wav", .5 * np.sin(2 * np.pi * 90 * t[:20000]) * np.exp(-t[:20000] * 8))
    return [*lote, str(d / "04.mp4")], str(d / "baiao.wav"), str(d / "porta.wav")


def gestos(g, cena=0):
    """O que o APPLE.md pede dos gestos, com toque de verdade: seguir o dedo, resistir na borda, arremessar e agarrar no meio."""
    cdp = g.context.new_cdp_session(g)

    def dedo(pontos, soltar=True, ms=16):
        for i, (x, y) in enumerate(pontos):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove" if i or not soltar and getattr(dedo, "preso", False) else "touchStart", "touchPoints": [{"x": x, "y": y}]})
            g.wait_for_timeout(ms)
        dedo.preso = not soltar
        if soltar:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def linha(x0, y0, x1, y1, n=8):
        return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]
    aberta = "document.querySelector('#caixa').open"
    onde = "document.querySelector('#caixa').getBoundingClientRect().top"
    volta = g.evaluate("location.hash")
    raiz = "/".join(volta.split("/")[:3])
    g.evaluate("h => { location.hash = h; }", raiz + "/roteiro")
    g.locator("#roteiro").wait_for()

    def abrir():
        g.locator("#por-som").tap()
        g.wait_for_timeout(700)
        return g.evaluate(onde)
    y = abrir()
    dedo(linha(195, y + 12, 195, y + 92), soltar=False)                               # desce com o dedo, 1 para 1 (menos os 10 px de folga)
    assert abs(g.evaluate(onde) - (y + 70)) < 4, (g.evaluate(onde), y)
    dedo([(195, y + 92)] * 8)                                                          # parou e soltou: volta para o lugar
    g.wait_for_timeout(700)
    assert g.evaluate(aberta) and abs(g.evaluate(onde) - y) < 1
    dedo(linha(195, y + 12, 195, y - 188), soltar=False)                              # para cima ela resiste
    assert y - 130 < g.evaluate(onde) < y - 40, (g.evaluate(onde), y)
    dedo([(195, y - 188)] * 8)
    g.wait_for_timeout(700)
    dedo(linha(195, y + 12, 195, y + 90, 4), ms=8)                                     # empurrao curto e rapido: vai embora
    g.wait_for_timeout(700)
    assert not g.evaluate(aberta)
    y = abrir()
    g.keyboard.press("Escape")                                                         # agarra no meio da saida e traz de volta
    g.wait_for_timeout(30)
    meio = g.evaluate("(() => { const c = document.querySelector('#caixa'); return [c.open, c.classList.contains('saindo'), c.getBoundingClientRect().top]; })()")
    assert meio[:2] == [False, True] and y + 5 < meio[2] < 760, (y, meio)
    dedo([(195, 825), (195, 700), (195, 560), (195, 420)] + [(195, 420)] * 8, ms=8)      # perto da borda de baixo: a janela ainda esta passando ali
    g.wait_for_timeout(700)
    assert g.evaluate(aberta) and abs(g.evaluate(onde) - y) < 1, g.evaluate(onde)
    g.locator("#caixa li").nth(1).get_by_role("button", name="Ouvir").tap()           # tocar continua funcionando
    g.mouse.click(195, 30)                                                             # fora da janela: fecha
    g.wait_for_timeout(500)
    assert g.evaluate("getComputedStyle(document.querySelector('#caixa')).display") == "none" and g.evaluate("document.querySelector('#app').style.transform") == ""

    a, b = (g.locator(f"#abas a[data-aba={x}]").bounding_box() for x in ("roteiro", "som"))
    cy = a["y"] + a["height"] / 2
    dedo(linha(a["x"] + 40, cy, b["x"] + 40, cy, 14))                                  # leva a pilula ate Voz e som
    expect(g.locator("#abas [aria-current]")).to_have_attribute("data-aba", "som")
    g.wait_for_timeout(600)
    p, b = g.locator("#abas .pilula").bounding_box(), g.locator("#abas a[data-aba=som]").bounding_box()
    assert abs(p["x"] - b["x"]) < 1 and abs(p["width"] - b["width"]) < 1, (p, b)

    g.evaluate("h => { location.hash = h; }", raiz + "/cenas")
    g.locator(".cenas a").nth(cena).tap()
    img = g.locator("#palco.arrasta img")
    img.wait_for()
    pal, foco = g.locator("#palco").bounding_box(), "parseFloat(document.querySelector('#palco img').style.objectPosition)"
    x, cy = pal["x"] + 60, pal["y"] + 200
    f0 = g.evaluate(foco)
    dedo(linha(x, cy, x + 50, cy, 5), ms=8)                                            # empurrao: continua andando depois de soltar
    f1 = g.evaluate(foco)
    g.wait_for_timeout(700)
    assert g.evaluate(foco) < f1 - 2 < f0, (f0, f1, g.evaluate(foco))
    dedo(linha(x, cy, x + 120, cy, 6) * 1, ms=8)
    g.wait_for_timeout(700)
    dedo(linha(x, cy, x + 130, cy), soltar=False)                                      # ja na borda: estica e volta
    estica = g.evaluate("new DOMMatrix(getComputedStyle(document.querySelector('#palco img')).transform).e")
    assert g.evaluate(foco) == 0 and 20 < estica < 110, (g.evaluate(foco), estica)
    dedo([(x + 130, cy)] * 6)
    g.wait_for_timeout(700)
    assert g.evaluate("new DOMMatrix(getComputedStyle(document.querySelector('#palco img')).transform).e") == 0
    g.reload()
    img.wait_for()
    assert g.evaluate(foco) == 0                                                       # ficou guardado onde parou

    g.emulate_media(reduced_motion="reduce")
    g.evaluate("h => { location.hash = h; }", raiz + "/roteiro")
    g.locator("#por-som").tap()
    for _ in range(6):                                                                 # menos movimento: so aparece, nada desliza
        assert g.evaluate("[document.querySelector('#caixa').style.transform, document.querySelector('#app').style.transform, document.querySelector('.corpo').style.transform].join('')") == ""
        g.wait_for_timeout(40)
    g.keyboard.press("Escape")
    g.wait_for_timeout(500)
    assert not g.evaluate(aberta)
    g.emulate_media(reduced_motion="no-preference")
    g.evaluate("h => { location.hash = h; }", volta)


def principal():
    from edge_falso import EdgeFalso
    edge, porta = EdgeFalso().subir(), porta_livre()
    amb = {**os.environ, "EDGE_FALSO": f"127.0.0.1:{edge.porta}", "PYTHONPATH": f"{RAIZ}:{RAIZ}/tests/falso"}
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "crecrole.servidor:app", "--port", str(porta), "--no-access-log"], env=amb)
    base = f"http://localhost:{porta}/"
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "health")
            break
        except OSError:
            time.sleep(.3)
    lote, musica, porta_som = arquivos()
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
            ctx = nav.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, permissions=["microphone"], accept_downloads=True)
            g = ctx.new_page()
            erros = []
            g.on("pageerror", lambda e: erros.append(f"PAGINA: {e}"))
            g.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
            n = [0]

            def foto(nome):
                n[0] += 1
                g.screenshot(path=FOTOS / f"{n[0]:02d}-{nome}.png")

            def passo(t):
                print("-", t, flush=True)

            passo("primeiro acesso com o codigo do terminal")
            g.goto(base)
            expect(g.get_by_role("heading", name="Crie a conta do administrador")).to_be_visible()
            g.keyboard.press("Escape")                                              # Esc nao pula a porta
            g.keyboard.press("Escape")
            expect(g.get_by_label("Código")).to_be_visible()
            foto("primeiro-acesso")
            codigo = subprocess.run([sys.executable, "-m", "crecrole.contas", "codigo"], env=amb, capture_output=True, text=True).stdout.split()[1]
            g.get_by_label("Código").fill("1111-1111" if codigo != "1111-1111" else "2222-2222")
            g.get_by_label("Nome").fill("Igor")
            g.get_by_label("Senha", exact=True).fill("carcara do sertao")
            g.get_by_role("button", name="Criar conta").tap()
            expect(g.get_by_role("alert")).to_contain_text("não confere")
            erros[:] = [e for e in erros if "400" not in e]                          # o 400 de proposito
            g.get_by_label("Código").fill(codigo)
            g.get_by_role("button", name="Criar conta").tap()

            passo("primeira historia")
            expect(g.get_by_role("button", name="Escrever história")).to_be_visible()
            foto("vazio")
            g.get_by_role("button", name="Escrever história").tap()
            g.get_by_label("Título").fill("A flecha")
            g.keyboard.press("Enter")
            expect(g.get_by_role("link", name="Roteiro")).to_have_attribute("aria-current", "page")

            passo("escrever o roteiro com os botoes")
            t = g.locator("#roteiro")
            t.tap()
            g.keyboard.type("Todo mundo sabe: beija-flor já nasce com pressa.")
            g.get_by_role("button", name="Tremor").tap()
            g.keyboard.press("Enter")
            g.keyboard.type("Guarda: Abra o portão!")
            g.get_by_role("button", name="Som").tap()
            foto("escolher-som")
            busca, linhas = g.get_by_label("Procurar um som"), g.locator("#caixa li[data-i]:visible")
            assert linhas.count() >= 165
            g.wait_for_timeout(700)
            alto = g.locator("#caixa").bounding_box()["y"]
            busca.fill("lobo")                                                       # acha pelo apelido
            expect(linhas).to_have_count(1)
            expect(linhas).to_contain_text("uivo")
            busca.fill("PEDRA eco")                                                  # e pela descricao, em qualquer ordem
            expect(linhas).to_have_text(re.compile("passos na pedra"))
            busca.fill("helicóptero")
            expect(g.locator("#caixa .nada")).to_be_visible()
            busca.fill("")
            g.get_by_label("Grupo").select_option("Fogo")
            expect(linhas).to_have_count(5)
            g.get_by_label("Grupo").select_option("")
            busca.fill("flecha")
            assert abs(g.locator("#caixa").bounding_box()["y"] - alto) < 1             # a janela nao pula enquanto a pessoa procura
            foto("procurar-som")
            g.get_by_role("button", name="Usar flecha", exact=True).tap()
            g.get_by_role("button", name="Continuar a cena").tap()
            g.keyboard.type("E ela fugiu correndo.")
            g.keyboard.press("Enter")
            g.keyboard.type("Ele puxou o arco e disparou.\nA flecha rasgou a lona.")
            assert t.input_value() == ("Todo mundo sabe: beija-flor já nasce com pressa. [tremor]\nGuarda: Abra o portão! [som: flecha]\n+ E ela fugiu correndo.\n"
                                       "Ele puxou o arco e disparou.\nA flecha rasgou a lona."), t.input_value()
            expect(g.locator("#guardado")).to_have_text("Guardado", timeout=6000)
            expect(g.locator("#contas")).to_contain_text("4 cenas")
            expect(g.locator("#contas")).to_contain_text("para passar de 1 minuto")
            alturas = g.evaluate("[document.querySelector('#roteiro').getBoundingClientRect().height, document.querySelector('#espelho').getBoundingClientRect().height, document.querySelector('#roteiro').scrollHeight]")
            assert max(alturas) - min(alturas) <= 1, alturas                       # numeros alinhados com o texto
            foto("roteiro")
            g.get_by_role("button", name="É, criar personagem").tap()
            expect(g.locator("#contas")).not_to_contain_text("é um personagem falando")

            passo("enviar varios arquivos de uma vez")
            g.get_by_role("link", name="Cenas").tap()
            expect(g.get_by_role("heading", name="Faltam 4 cenas")).to_be_visible()
            with g.expect_file_chooser() as fc:
                g.get_by_role("button", name="Enviar vários arquivos").tap()
            fc.value.set_files(lote)
            expect(g.locator("#caixa")).to_contain_text("Enviar 6 arquivos?")
            foto("conferir-envio")
            g.get_by_role("button", name="Enviar", exact=True).tap()
            expect(g.get_by_role("heading", name="Todas as cenas prontas")).to_be_visible(timeout=30000)
            foto("cenas")

            passo("arrumar o personagem")
            g.locator(".cenas a").nth(1).tap()
            boneco = g.locator(".boneco")
            expect(boneco).to_be_visible(timeout=60000)
            g.wait_for_timeout(300)
            a = boneco.bounding_box()
            g.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
            g.mouse.down()
            g.mouse.move(a["x"] + a["width"] / 2 + 50, a["y"] + a["height"] / 2 - 20, steps=6)
            g.mouse.up()
            b = boneco.bounding_box()
            assert abs(b["x"] - a["x"] - 50) < 2 and abs(b["y"] - a["y"] + 20) < 2, (a, b)
            g.get_by_label("Movimento").select_option("corre_direita")
            g.locator("[data-ajuste=tam]").fill("0.5")
            g.get_by_label("Virar para o outro lado").check()
            g.wait_for_timeout(500)
            g.reload()
            expect(boneco).to_be_visible(timeout=10000)
            c = boneco.bounding_box()
            assert g.get_by_label("Movimento").input_value() == "corre_direita" and abs(c["height"] - g.locator("#palco").bounding_box()["height"] * .5) < 3
            foto("personagem")

            passo("enquadrar a imagem deitada e trocar a ordem das poses")
            g.evaluate("location.hash = location.hash.split('/').slice(0, 4).join('/')")
            g.locator(".cenas a").nth(0).tap()
            pal = g.locator("#palco.arrasta").bounding_box()
            g.mouse.move(pal["x"] + 100, pal["y"] + 100)
            g.mouse.down()
            g.mouse.move(pal["x"] + 180, pal["y"] + 100, steps=5)
            g.mouse.up()
            g.wait_for_timeout(400)
            assert g.evaluate("document.querySelector('#palco img').style.objectPosition.split('%')[0] < 45")
            g.get_by_role("link", name="Próxima cena").tap()
            g.get_by_role("link", name="Próxima cena").tap()
            expect(g.get_by_role("heading", name="Cena 3 de 4")).to_be_visible()
            antes = g.locator(".poses img").first.get_attribute("alt")
            g.get_by_role("button", name="Pose 1 para depois").tap()
            expect(g.locator(".poses img").first).not_to_have_attribute("alt", antes)

            passo("vozes, musica, som novo e legenda")
            g.get_by_role("link", name="Voz e som").tap()
            g.get_by_text("Uma voz por personagem", exact=True).tap()
            guarda = g.locator(".voz[data-quem=Guarda]")
            guarda.locator("[data-campo=voz]").select_option("local:severino")
            guarda.locator("[data-campo=tom]").fill("-3")
            expect(guarda.locator("data").nth(1)).to_have_text("−3 grave")
            resumo = guarda.locator("[data-resumo]")
            expect(resumo).to_have_text("natural")
            guarda.locator("summary").tap()
            guarda.get_by_label("Efeito").select_option("monstro")
            guarda.locator("[data-eq=grave]").fill("2")
            guarda.locator("[data-eq=s]").fill("1")
            expect(resumo).to_have_text("Monstro, grave +2, S suave")
            foto("equalizador")
            guarda.get_by_role("button", name="Voltar ao natural").tap()
            expect(resumo).to_have_text("natural")
            g.locator("#recados").get_by_role("button", name="Desfazer").tap()
            expect(resumo).to_have_text("Monstro, grave +2, S suave")
            with g.expect_response(re.compile("amostras/.*mp3"), timeout=60000):
                guarda.get_by_role("button", name="Ouvir").tap()
            foto("vozes")
            g.reload()
            expect(g.locator(".voz[data-quem=Guarda] [data-resumo]")).to_have_text("Monstro, grave +2, S suave")
            with g.expect_file_chooser() as fc:
                g.get_by_role("button", name="Enviar música").tap()
            fc.value.set_files(musica)
            expect(g.get_by_role("radio", name=re.compile("baiao"))).to_be_checked(timeout=10000)
            g.get_by_label("Nome do som novo").fill("Porta batendo")
            with g.expect_file_chooser() as fc:
                g.get_by_role("button", name="Enviar som").tap()
            fc.value.set_files(porta_som)
            expect(g.locator("#s-sons li", has_text="porta batendo").first).to_be_visible(timeout=10000)
            g.locator(".cores label").nth(1).tap()
            expect(g.locator(".cores input").nth(1)).to_be_checked()
            g.locator("#s-legenda").scroll_into_view_if_needed()
            foto("legenda")

            passo("conferencia: mede com a voz e leva ate o lugar")
            g.get_by_role("link", name="Vídeo").tap()
            linha = g.locator(".linha-conferir")
            expect(linha).to_contain_text(re.compile("para arrumar"))
            linha.tap()
            pontos = g.locator(".conferir")
            expect(pontos).to_contain_text("O TikTok só paga acima de 1 minuto")
            expect(g.locator(".medindo")).to_contain_text("medidos com a voz", timeout=120000)
            foto("conferencia")
            pontos.locator("button[data-ir=cenas]", has_text="deitada").first.tap()
            expect(g.locator(".alto .nome")).to_contain_text("Cena 1 de")
            g.go_back()
            g.get_by_role("link", name="Vídeo").tap()
            linha.tap()
            pontos.locator("button[data-ir=roteiro][data-linha]:not([data-linha=''])").first.tap()
            expect(g.locator("#espelho .acesa")).to_be_visible()
            assert g.evaluate("document.activeElement.id") != "roteiro"                 # mostra a linha sem abrir o teclado

            passo("previa")
            g.get_by_role("link", name="Vídeo").tap()
            g.get_by_role("button", name="Gerar prévia").tap()
            expect(g.get_by_role("progressbar")).to_be_visible()
            foto("andamento")
            expect(g.locator(".tela video")).to_be_visible(timeout=120000)
            g.wait_for_function("document.querySelector('.tela video').readyState >= 1")
            g.get_by_role("button", name="Ir para a cena 3").tap()
            g.wait_for_function("(() => { const v = document.querySelector('.tela video'); return v.currentTime > 5 && !v.paused; })()", timeout=10000)
            foto("previa")

            passo("video final e download")
            g.get_by_role("button", name="Gerar vídeo final").tap()
            baixa = g.get_by_role("link", name=re.compile("Baixar vídeo final"))
            expect(baixa).to_be_visible(timeout=180000)
            foto("final")
            with g.expect_download() as d:
                baixa.tap()
            assert d.value.suggested_filename == "A flecha.mp4"
            d.value.save_as(FOTOS / "final.mp4")
            from crecrole.ferramentas import examinar
            i = examinar(FOTOS / "final.mp4")
            assert i["w"] == 1080 and i["audio"] and 8 < i["dur"] < 25, i

            passo("ligar o Buffer e agendar")
            fim = g.evaluate("location.hash")
            g.evaluate("location.hash = '#/redes'")
            g.get_by_label("Chave do Buffer").fill(CHAVE)
            g.get_by_role("button", name="Ligar o Buffer").tap()
            expect(g.get_by_role("heading", name="Contas ligadas")).to_be_visible()
            assert CHAVE not in g.content()
            g.evaluate("h => { location.hash = h; }", fim)
            g.get_by_role("button", name="Agendar postagem").tap()
            expect(g.locator("#f-agendar")).to_be_visible()
            assert g.evaluate("document.activeElement.id") == "caixa"                    # nao abre o teclado
            g.get_by_label("Texto").fill("Você teria descido? #medo")
            g.get_by_label("Hashtags").fill("a b c d e")
            expect(g.locator("#vai")).to_be_disabled()                                   # 6 hashtags com a do texto
            expect(g.locator("#caixa .nota.erro")).to_contain_text("até 5 hashtags")
            g.get_by_label("Hashtags").fill("fantasia #sertão")
            g.locator("[name=redes][value=facebook]").uncheck()
            expect(g.locator("#vai")).to_have_text("Falta o título do YouTube")
            expect(g.locator("#vai")).to_be_disabled()
            titulo = g.get_by_label("Título no YouTube")
            titulo.fill("Quem <abriu>?")
            expect(g.locator("#caixa .nota.erro")).to_contain_text("não aceita os sinais")
            g.locator("[name=redes][value=youtube]").uncheck()
            expect(titulo).to_be_hidden()
            expect(g.locator("#vai")).to_have_text("Agendar em 3 redes")
            g.locator("[name=redes][value=youtube]").check()
            titulo.fill("Ninguém quis abrir a porta")
            expect(g.locator("#vai")).to_have_text("Agendar em 4 redes")
            foto("agendar")
            titulo.scroll_into_view_if_needed()
            foto("agendar-titulo")
            g.evaluate("window.antes = new Date(document.querySelector('[name=quando]').value).toISOString()")
            g.locator("#vai").tap()
            e = g.locator("[data-envio]")
            expect(e).to_contain_text("TikTok Agendado", timeout=20000)
            expect(e).to_contain_text("Instagram Agendado")
            expect(e).to_contain_text("YouTube Agendado")
            assert sorted(p["channelId"] for p in BUFFER.posts.values()) == ["c-ig", "c-tt", "c-yt"]
            assert [p["metadata"]["youtube"]["title"] for p in BUFFER.posts.values() if p["channelId"] == "c-yt"] == ["Ninguém quis abrir a porta"]
            assert {p["dueAt"] for p in BUFFER.posts.values()} == {g.evaluate("window.antes")}      # a hora do celular chega certa
            assert {p["text"] for p in BUFFER.posts.values()} == {"Você teria descido? #medo\n\n#fantasia #sertão"}
            foto("agendado")
            g.get_by_role("button", name="Copiar texto sem hashtag").tap()
            expect(g.locator("#recados")).to_contain_text("Texto copiado")
            with g.expect_download() as d:
                e.get_by_role("link", name="Vídeo").tap()
            assert d.value.suggested_filename == "A flecha.mp4"
            g.get_by_label("Já postei").check()
            expect(e).to_contain_text("Kwai Postado")
            g.locator("[data-mais]").tap()
            g.get_by_role("menuitem", name="Cancelar postagem").tap()
            g.locator("#caixa").get_by_role("button", name="Cancelar postagem").tap()
            expect(e).to_contain_text("TikTok Cancelado")
            assert BUFFER.posts == {}

            passo("agendar de novo onde ja saiu pergunta antes")
            g.get_by_role("button", name="Agendar postagem").tap()
            kwai = g.locator("[name=redes][value=kwai]")
            expect(kwai).not_to_be_checked()                                             # ja foi ao ar: comeca desmarcada
            expect(g.locator("#caixa label", has=kwai)).to_contain_text("Já saiu, ")
            for r in ("tiktok", "instagram", "youtube"):
                expect(g.locator(f"[name=redes][value={r}]")).to_be_checked()
                g.locator(f"[name=redes][value={r}]").uncheck()
            kwai.check()
            g.locator("#vai").tap()
            expect(g.locator("#caixa .nota.erro")).to_contain_text("já saiu no Kwai em ")
            expect(g.locator("#vai")).to_have_text("Agendar mesmo assim")
            foto("ja-saiu")
            g.locator("#vai").tap()
            expect(g.locator("[data-envio]")).to_have_count(2)
            erros[:] = [e for e in erros if "409" not in e]                              # o 409 de proposito
            g.locator("[data-mais]").first.tap()
            g.get_by_role("menuitem", name="Cancelar postagem").tap()
            g.locator("#caixa").get_by_role("button", name="Cancelar postagem").tap()
            expect(g.locator("[data-envio]").first).to_contain_text("Kwai Cancelado")

            passo("mudar o roteiro avisa que o video ficou antigo")
            g.get_by_role("link", name="Roteiro").tap()
            t.tap()
            g.keyboard.press("Control+End")
            g.keyboard.type(" Fim.")
            expect(g.locator("#guardado")).to_have_text("Guardado", timeout=6000)
            g.get_by_role("link", name="Vídeo").tap()
            expect(g.locator("#video")).to_contain_text("Você mudou a história depois deste vídeo")

            passo("gravar a propria voz")
            g.get_by_role("link", name="Voz e som").tap()
            g.get_by_text("Minha gravação", exact=True).tap()
            g.get_by_role("link", name="Cenas").tap()
            g.locator(".cenas a").nth(3).tap()
            g.get_by_role("button", name="Gravar").tap()
            g.wait_for_timeout(1800)
            g.get_by_role("button", name="Parar e guardar").tap()
            expect(g.locator("audio")).to_be_visible(timeout=15000)
            foto("gravacao")

            passo("digitar e trocar de aba na hora ja mostra a cena nova")
            g.get_by_role("link", name="Roteiro").tap()
            t.tap()
            g.keyboard.press("Control+End")
            g.keyboard.type("\nCena escrita correndo.")
            g.get_by_role("link", name="Cenas").tap()
            expect(g.locator(".cenas li")).to_have_count(5, timeout=5000)
            expect(g.get_by_role("heading", name="Falta 1 cena")).to_be_visible()

            passo("espelhar, arrastar e mudar o tamanho sem o personagem pular")
            g.locator(".cenas a").nth(1).tap()
            expect(boneco).to_be_visible(timeout=10000)
            g.get_by_label("Virar para o outro lado").uncheck()
            g.wait_for_timeout(500)
            g.evaluate("scrollTo(0, 0)")
            a = boneco.bounding_box()
            g.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
            g.mouse.down()
            g.mouse.move(a["x"] + a["width"] / 2 - 60, a["y"] + a["height"] / 2, steps=4)
            g.mouse.up()
            g.locator("[data-ajuste=tam]").fill("0.55")
            b = boneco.bounding_box()
            assert abs((b["x"] + b["width"] / 2) - (a["x"] + a["width"] / 2 - 60)) < 3, (a, b)

            passo("gestos: janela, abas, imagem e aviso seguem o dedo")
            gestos(g)

            passo("convidar outra pessoa")
            fim = g.evaluate("location.hash")
            g.evaluate("location.hash = '#/conta'")
            g.get_by_label("Nome da pessoa").fill("Maria")
            g.get_by_role("button", name="Criar acesso").tap()
            texto = g.locator("#convite").input_value()
            assert texto.startswith(f"Crecrole: {base}\nNome: Maria\nSenha provisória: "), texto
            foto("convite")
            g.get_by_role("button", name="Copiar").tap()
            expect(g.locator("#copiar")).to_have_text("Copiado")
            g.get_by_role("button", name="Pronto").tap()
            expect(g.locator(".pessoas li")).to_contain_text("Ainda não entrou")
            foto("pessoas")
            ctx2 = nav.new_context(viewport={"width": 360, "height": 640}, has_touch=True, is_mobile=True, color_scheme="dark")
            m = ctx2.new_page()
            m.on("pageerror", lambda e: erros.append(f"PAGINA DA MARIA: {e}"))
            m.goto(base)
            m.get_by_label("Nome").fill("maria")
            m.get_by_label("Senha", exact=True).fill(re.search("provisória: (.*)", texto)[1])
            m.screenshot(path=FOTOS / "maria-entrar.png")
            m.keyboard.press("Enter")
            expect(m.get_by_role("heading", name="Olá, Maria")).to_be_visible()
            m.get_by_role("button", name="Mostrar").tap()
            m.get_by_label("Senha", exact=True).fill("arara")
            expect(m.locator("#medida")).to_have_text("Faltam 3 letras ou números.")      # avisa enquanto digita
            m.get_by_label("Senha", exact=True).fill("arara azul 77")
            expect(m.locator("#medida")).to_have_text("Tamanho certo.")
            m.screenshot(path=FOTOS / "maria-senha.png")
            m.get_by_role("button", name="Guardar senha").tap()
            expect(m.get_by_role("button", name="Escrever história")).to_be_visible()      # nao ve as do Igor
            m.screenshot(path=FOTOS / "maria-varal.png")
            m.goto(base + "#/h/" + fim.split("/")[2] + "/roteiro")                    # endereco copiado do Igor
            expect(m.get_by_role("button", name="Escrever história")).to_be_visible()
            m.get_by_role("link", name="Conta de Maria").tap()
            expect(m.get_by_role("button", name="Sair", exact=True)).to_be_visible()
            assert m.get_by_text("Pessoas").count() == 0

            passo("a sessao cai no meio do texto e nada se perde")
            m.evaluate("location.hash = '#/'")
            m.get_by_role("button", name="Escrever história").tap()
            m.get_by_label("Título").fill("A cuia")
            m.keyboard.press("Enter")
            m.locator("#roteiro").tap()
            ctx2.clear_cookies()
            m.keyboard.type("Uma frase que nao pode sumir.")
            expect(m.get_by_role("button", name="Entrar")).to_be_visible(timeout=6000)
            m.get_by_label("Nome").fill("Maria")
            m.get_by_label("Senha", exact=True).fill("arara azul 77")
            m.get_by_role("button", name="Entrar").tap()
            expect(m.locator("#guardado")).to_have_text("Guardado", timeout=6000)
            m.reload()
            expect(m.locator("#roteiro")).to_have_value("Uma frase que nao pode sumir.")
            assert m.evaluate("document.documentElement.scrollWidth") <= 360

            passo("a rede cai no meio do texto e nada se perde")
            r2 = m.locator("#roteiro")
            ctx2.set_offline(True)
            r2.fill("Uma frase que nao pode sumir.\nOutra, escrita sem rede.")
            expect(m.locator("#guardado")).to_contain_text("neste aparelho", timeout=8000)
            m.screenshot(path=FOTOS / "sem-rede.png")
            m.get_by_role("link", name="Cenas").tap()                                    # troca de aba ainda sem rede
            expect(m.locator(".cenas")).to_be_visible()
            ctx2.set_offline(False)
            expect(m.locator(".cenas li")).to_have_count(2, timeout=15000)               # chegou sozinho, sem voltar ao Roteiro
            m.get_by_role("link", name="Roteiro").tap()
            expect(r2).to_have_value("Uma frase que nao pode sumir.\nOutra, escrita sem rede.")
            ctx2.set_offline(True)
            r2.fill("Uma frase que nao pode sumir.\nOutra, escrita sem rede.\nE a terceira.")
            expect(m.locator("#guardado")).to_contain_text("neste aparelho", timeout=8000)
            onde = m.url
            m.goto("about:blank")                                                        # fechou a pagina sem rede
            ctx2.set_offline(False)
            m.goto(onde)
            expect(r2).to_have_value("Uma frase que nao pode sumir.\nOutra, escrita sem rede.\nE a terceira.")
            assert not [k for k in m.evaluate("Object.keys(localStorage)") if k.startswith("roteiro:")]      # ja foi para o servidor

            passo("dois aparelhos no mesmo roteiro: a pessoa escolhe")
            pc = ctx2.new_page()
            pc.goto(onde)
            expect(pc.locator("#roteiro")).to_have_value(r2.input_value())
            r2.fill("Do celular, com mais uma linha.\nE outra.")
            r2.blur()
            expect(m.locator("#guardado")).to_have_text("Guardado", timeout=6000)
            pc.locator("#roteiro").fill("Do computador.")
            pc.locator("#roteiro").blur()
            expect(pc.get_by_role("heading", name="O roteiro mudou em outro aparelho")).to_be_visible()
            expect(pc.locator(".duas-versoes")).to_contain_text("Do celular")
            pc.wait_for_timeout(600)
            pc.screenshot(path=FOTOS / "dois-aparelhos.png")
            pc.get_by_role("button", name="Usar o do outro").tap()
            expect(pc.locator("#roteiro")).to_have_value("Do celular, com mais uma linha.\nE outra.")
            pc.get_by_role("button", name="Desfazer").tap()
            expect(pc.locator("#roteiro")).to_have_value("Do computador.")
            r2.fill("Do celular de novo.")
            r2.blur()
            m.get_by_role("button", name="Ficar com este").tap()
            expect(m.locator("#guardado")).to_have_text("Guardado", timeout=6000)
            pc.reload()
            expect(pc.locator("#roteiro")).to_have_value("Do celular de novo.")
            pc.close()

            passo("suspender tira a pessoa na hora")
            g.get_by_label("Pode entrar").tap()
            expect(g.locator("#recados")).to_contain_text("não consegue mais entrar")
            g.get_by_role("button", name="Desfazer").tap()
            expect(g.locator(".pessoas li")).not_to_contain_text("Suspenso")
            g.get_by_label("Pode entrar").tap()
            expect(g.locator(".pessoas li")).to_contain_text("Suspenso")
            m.reload()
            m.get_by_label("Nome").fill("Maria")
            m.get_by_label("Senha", exact=True).fill("arara azul 77")
            m.get_by_role("button", name="Entrar").tap()
            expect(m.get_by_role("alert")).to_contain_text("suspenso")
            g.get_by_role("button", name="Mais opções de Maria").tap()
            foto("menu")
            g.get_by_role("menuitem", name="Apagar Maria").tap()
            foto("apagar-pessoa")
            g.locator("#caixa").get_by_role("button", name="Apagar Maria").tap()
            expect(g.locator(".pessoas")).to_have_count(0)
            ctx2.close()
            g.evaluate("h => { location.hash = h; }", "/".join(fim.split("/")[:3]) + "/cenas")
            expect(g.locator(".cenas")).to_be_visible()

            passo("historia horizontal, do comeco ao YouTube Studio")
            g.get_by_role("link", name="Histórias").tap()
            g.locator("#nova").tap()
            g.get_by_label("Título").fill("A longa")
            g.locator("#caixa label", has_text="Horizontal").tap()
            foto("nova-historia")
            g.get_by_role("button", name="Criar história").tap()
            g.locator("#roteiro").fill("A vila dormia. [som: grilos]\nO sino bateu, e ninguém levantou da cama. [som: sino]")
            g.locator("#roteiro").blur()
            expect(g.locator("#contas")).to_contain_text("chegar a 8 minutos")
            g.get_by_role("link", name="Cenas").tap()
            with g.expect_file_chooser() as fc:
                g.get_by_role("button", name="Enviar vários arquivos").tap()
            em_pe = Path(lote[0]).with_name("002.png")
            em_pe.write_bytes(Path(lote[3]).read_bytes())
            fc.value.set_files([lote[0], str(em_pe)])
            g.locator("#caixa").get_by_role("button", name="Enviar", exact=True).tap()
            expect(g.get_by_role("heading", name="Todas as cenas prontas")).to_be_visible(timeout=20000)
            q = g.locator(".cenas .quadro").first.bounding_box()
            assert abs(q["width"] / q["height"] - 16 / 9) < 0.03, q
            foto("cenas-horizontal")
            g.locator(".cenas a").nth(1).tap()
            g.locator("#palco img").wait_for()
            pal = g.locator("#palco").bounding_box()
            assert abs(pal["width"] / pal["height"] - 16 / 9) < 0.03 and pal["width"] > 340, pal
            foto("cena-horizontal")
            expect(g.locator("#dica")).to_contain_text("Arraste")                       # imagem em pe numa tela deitada: escolhe a parte
            g.go_back()
            g.get_by_role("link", name="Vídeo").tap()
            g.get_by_role("button", name="Gerar prévia").tap()
            expect(g.locator(".tela video")).to_be_visible(timeout=120000)
            v = g.locator(".tela").bounding_box()
            assert abs(v["width"] / v["height"] - 16 / 9) < 0.03, v
            expect(g.locator("#envios")).to_contain_text("só publica Shorts")
            assert g.get_by_role("link", name="Abrir o YouTube Studio").get_attribute("href") == "https://studio.youtube.com" and g.locator("#agendar").count() == 0
            g.wait_for_timeout(500)
            foto("video-horizontal")
            g.locator(".linha-conferir").tap()
            expect(g.locator(".conferir")).to_contain_text("a partir de 8 minutos")
            g.get_by_role("button", name="Fechar").tap()
            g.get_by_role("button", name="Mais opções").tap()
            g.get_by_role("menuitem", name="Mudar para vertical").tap()
            expect(g.locator("#recados")).to_contain_text("agora é vertical")
            v = g.locator(".tela").bounding_box()
            assert v["height"] > v["width"], v
            g.get_by_role("button", name="Desfazer").tap()
            g.wait_for_timeout(800)
            v = g.locator(".tela").bounding_box()
            assert v["width"] > v["height"], v
            g.get_by_role("button", name="Mais opções").tap()
            g.get_by_role("menuitem", name="Apagar história").tap()
            g.locator("#caixa").get_by_role("button", name="Apagar história").tap()
            g.locator(".historia").first.wait_for()

            passo("lista de historias e apagar")
            expect(g.locator(".historia").nth(0)).to_contain_text("A flecha")
            foto("historias")
            g.locator(".historia").nth(0).tap()
            g.get_by_role("button", name="Mais opções").tap()
            g.get_by_role("menuitem", name="Apagar história").tap()
            g.locator("#caixa").get_by_role("button", name="Apagar história").tap()
            expect(g.get_by_role("button", name="Escrever história")).to_be_visible()
            expect(g.locator("#recados")).to_contain_text("recuperar por 7 dias")

            passo("copia de seguranca: recuperar a apagada, baixar tudo e abrir")
            g.evaluate("location.hash = '#/conta'")
            g.get_by_role("button", name="Recuperar história").tap()
            g.wait_for_timeout(600)
            foto("recuperar")
            g.get_by_role("button", name=re.compile("Recuperar A flecha")).first.tap()
            expect(g.locator("#recados")).to_contain_text("está na sua lista")
            expect(g.locator("#s-copia .falta")).to_have_text("Nunca")
            with g.expect_download() as d:
                g.get_by_role("link", name=re.compile("Baixar tudo")).tap()
            zipe = Path(lote[0]).with_name(d.value.suggested_filename)
            d.value.save_as(zipe)
            assert zipe.name.startswith("crecrole 20") and zipe.stat().st_size > 100_000, zipe
            g.reload()
            expect(g.locator("#s-copia")).to_contain_text("Baixada por você")
            expect(g.locator("#s-copia .falta")).to_have_count(0)
            g.locator("#s-copia").scroll_into_view_if_needed()
            foto("copia")
            with g.expect_file_chooser() as fc:
                g.get_by_role("button", name="Abrir cópia baixada").tap()
            fc.value.set_files([str(zipe)])
            expect(g.get_by_role("heading", name=re.compile("1 história voltou"))).to_be_visible(timeout=30000)
            expect(g.locator("#caixa .lista")).to_have_text("A flecha (cópia)")
            g.wait_for_timeout(500)
            foto("copia-aberta")
            g.get_by_role("button", name="Entendi").tap()
            g.evaluate("location.hash = '#/'")
            expect(g.locator(".historia")).to_have_count(2)
            g.locator(".historia").first.tap()
            expect(g.locator(".cenas .quadro img").first).to_be_visible()                 # voltou com as imagens
            largura = g.evaluate("document.documentElement.scrollWidth")
            assert largura <= 390, largura
            nav.close()
            assert not erros, erros
        print("TUDO CERTO. Fotos em", FOTOS)
    finally:
        srv.terminate()


if __name__ == "__main__":
    principal()

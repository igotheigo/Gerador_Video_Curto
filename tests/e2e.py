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
import conftest  # noqa: E402,F401 - prepara a pasta de dados descartavel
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

            passo("primeira historia")
            g.goto(base)
            foto("vazio")
            g.get_by_role("button", name="Escreva a primeira história").tap()
            g.get_by_label("Título").fill("A flecha")
            g.keyboard.press("Enter")
            expect(g.get_by_role("link", name="Roteiro")).to_have_attribute("aria-current", "page")

            passo("escrever o roteiro com os botoes")
            t = g.locator("#roteiro")
            t.tap()
            g.keyboard.type("Todo mundo sabe: beija-flor já nasce com pressa.")
            g.get_by_role("button", name="Tremor").tap()
            g.keyboard.press("Enter")
            g.keyboard.type("Guarda: Solte a princesa!")
            g.get_by_role("button", name="Som").tap()
            foto("escolher-som")
            g.locator("dialog li", has_text="flecha").get_by_role("button", name="Usar").tap()
            g.get_by_role("button", name="Continuar a cena").tap()
            g.keyboard.type("E ela fugiu correndo.")
            g.keyboard.press("Enter")
            g.keyboard.type("Ele puxou o arco e disparou.\nA flecha cortou a corda.")
            assert t.input_value() == ("Todo mundo sabe: beija-flor já nasce com pressa. [tremor]\nGuarda: Solte a princesa! [som: flecha]\n+ E ela fugiu correndo.\n"
                                       "Ele puxou o arco e disparou.\nA flecha cortou a corda."), t.input_value()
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
            expect(g.locator("dialog")).to_contain_text("Enviar 6 arquivos?")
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
            guarda.locator("select").select_option("local:santa")
            guarda.locator("[data-campo=tom]").fill("-3")
            expect(guarda.locator("output").nth(1)).to_have_text("−3 grave")
            with g.expect_response(re.compile("amostras/.*mp3"), timeout=60000):
                guarda.get_by_role("button", name="Ouvir").tap()
            foto("vozes")
            with g.expect_file_chooser() as fc:
                g.get_by_role("button", name="Enviar música").tap()
            fc.value.set_files(musica)
            expect(g.get_by_role("radio", name=re.compile("baiao"))).to_be_checked(timeout=10000)
            g.get_by_label("Nome do som novo").fill("Porta batendo")
            with g.expect_file_chooser() as fc:
                g.get_by_role("button", name="Enviar som").tap()
            fc.value.set_files(porta_som)
            expect(g.locator("#s-sons li", has_text="porta batendo")).to_be_visible(timeout=10000)
            g.locator(".cores label").nth(1).tap()
            expect(g.locator(".cores input").nth(1)).to_be_checked()
            g.locator("#s-legenda").scroll_into_view_if_needed()
            foto("legenda")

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

            passo("varal e apagar")
            g.get_by_role("link", name="Voltar para as histórias").tap()
            expect(g.locator(".folheto").nth(1)).to_contain_text("A flecha")
            foto("varal")
            g.locator(".folheto").nth(1).tap()
            g.get_by_role("button", name="Apagar história").tap()
            g.locator("dialog").get_by_role("button", name="Apagar história").tap()
            expect(g.get_by_role("button", name="Escreva a primeira história")).to_be_visible()
            largura = g.evaluate("document.documentElement.scrollWidth")
            assert largura <= 390, largura
            nav.close()
            assert not erros, erros
        print("TUDO CERTO. Fotos em", FOTOS)
    finally:
        srv.terminate()


if __name__ == "__main__":
    principal()

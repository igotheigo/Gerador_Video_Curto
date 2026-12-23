"""Servidor de mentira do Edge TTS, para testes sem acesso a Microsoft.

Fala o mesmo protocolo (WebSocket: speech.config, ssml, audio.metadata, audio, turn.end) que o pacote edge-tts
usa de verdade. A voz sai do Kokoro local, com 0,1 s de silencio antes e 0,8 s depois, como o servico faz.
"""
import asyncio
import json
import re
import threading
from html import unescape

import numpy as np
from aiohttp import WSMsgType, web

from crecrole import voz
from crecrole.alinhar import Alinhador
from crecrole.config import TAXA_SOM
from crecrole.ferramentas import rodar

LISTA = [
    {"ShortName": "pt-BR-AntonioNeural", "Gender": "Male", "Locale": "pt-BR"},
    {"ShortName": "pt-BR-FranciscaNeural", "Gender": "Female", "Locale": "pt-BR"},
    {"ShortName": "pt-BR-ThalitaMultilingualNeural", "Gender": "Female", "Locale": "pt-BR"},
    {"ShortName": "pt-PT-RaquelNeural", "Gender": "Female", "Locale": "pt-PT"},
    {"ShortName": "en-US-AndrewMultilingualNeural", "Gender": "Male", "Locale": "en-US"},
    {"ShortName": "af-ZA-AdriNeural", "Gender": "Female", "Locale": "af-ZA"},
]


class EdgeFalso:
    def __init__(self):
        self.pedidos, self.modo, self.guardado = [], "normal", {}
        self._k = self._a = None
        self._trava = threading.Lock()

    def _falar(self, texto, homem):
        with self._trava:
            if (texto, homem) not in self.guardado:
                self._k = self._k or voz.Kokoro()
                self._a = self._a or Alinhador(2)
                palavras = [p for p in re.split(r"\s+", texto) if re.search(r"\w", p)]
                x, _ = voz.aparar(self._k.falar({"voz": "local:alex" if homem else "local:dora", "falado": palavras,
                                                 "vel": 0, "tom": 0}))
                tempos, _ = self._a.alinhar(x, palavras)
                y = np.concatenate([np.zeros(TAXA_SOM // 10), x, np.zeros(int(TAXA_SOM * .8))]).astype(np.float32)
                mp3 = rodar(["-f", "f32le", "-ar", TAXA_SOM, "-ac", 1, "-i", "pipe:0", "-ar", 24000, "-b:a", "48k",
                             "-f", "mp3", "-"], entrada=y.tobytes()).stdout
                self.guardado[texto, homem] = mp3, [(re.sub(r"^\W+|\W+$", "", p), a + .1, b + .1)
                                                    for p, (a, b) in zip(palavras, tempos)]
            return self.guardado[texto, homem]

    async def ws(self, pedido):
        w = web.WebSocketResponse()
        await w.prepare(pedido)
        async for m in w:
            if m.type != WSMsgType.TEXT or "Path:ssml" not in m.data:
                continue
            ssml = m.data.split("\r\n\r\n", 1)[1]
            nome = re.search(r"\(([\w-]+), (\w+)\)|voice name='([^']+)'", ssml)
            texto = unescape(re.sub(r"<[^>]+>", "", ssml)).strip()
            self.pedidos.append({"ssml": ssml, "texto": texto})
            if self.modo == "bloqueado":
                await w.close()
                return w
            mp3, limites = await asyncio.to_thread(self._falar, texto, "Francisca" not in nome[0] and "Thalita" not in nome[0])
            await w.send_str("X-RequestId:1\r\nPath:turn.start\r\n\r\n{}")
            for p, a, b in limites:
                await w.send_str("X-RequestId:1\r\nContent-Type:application/json\r\nPath:audio.metadata\r\n\r\n" + json.dumps(
                    {"Metadata": [{"Type": "WordBoundary", "Data": {"Offset": int(a * 1e7), "Duration": int((b - a) * 1e7),
                                   "text": {"Text": p, "Length": len(p), "BoundaryType": "WordBoundary"}}}]}))
            cab = b"X-RequestId:1\r\nContent-Type:audio/mpeg\r\nPath:audio\r\n"
            for i in range(0, len(mp3), 4096):
                await w.send_bytes(len(cab).to_bytes(2, "big") + cab + mp3[i:i + 4096])
            await w.send_str("X-RequestId:1\r\nPath:turn.end\r\n\r\n{}")
        return w

    def subir(self, porta=0, ip="127.0.0.1"):
        pronto = threading.Event()

        def rodar_servidor():
            async def principal():
                app = web.Application()
                app.router.add_get("/ws", self.ws)
                app.router.add_get("/lista", lambda r: web.json_response(LISTA))
                r = web.AppRunner(app)
                await r.setup()
                s = web.TCPSite(r, ip, porta)
                await s.start()
                self.porta = s._server.sockets[0].getsockname()[1]
                pronto.set()
                await asyncio.Event().wait()
            asyncio.run(principal())
        threading.Thread(target=rodar_servidor, daemon=True).start()
        pronto.wait(10)
        return self


def apontar(porta, ip="127.0.0.1"):
    """Faz o pacote edge-tts conversar com o servidor de mentira."""
    import edge_tts.communicate
    import edge_tts.voices
    edge_tts.communicate.WSS_URL = f"ws://{ip}:{porta}/ws?x=1"
    edge_tts.voices.VOICE_LIST = f"http://{ip}:{porta}/lista?x=1"


if __name__ == "__main__":
    import sys
    EdgeFalso().subir(int(sys.argv[1]), "0.0.0.0")
    threading.Event().wait()

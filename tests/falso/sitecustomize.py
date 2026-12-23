"""So para testes: com EDGE_FALSO=ip:porta, todo processo Python conversa com o servidor de mentira do Edge."""
import os

if os.environ.get("EDGE_FALSO"):
    ip, porta = os.environ["EDGE_FALSO"].split(":")
    try:
        import edge_tts.communicate
        import edge_tts.voices
        edge_tts.communicate.WSS_URL = f"ws://{ip}:{porta}/ws?x=1"
        edge_tts.voices.VOICE_LIST = f"http://{ip}:{porta}/lista?x=1"
    except ImportError:
        pass

"""Fila dos trabalhos pesados: um por vez, cada um num processo que pode ser cancelado."""
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import traceback

PRIORIDADE = {"postar": -1, "recorte": 0, "medida": 0, "previa": 1, "final": 2}     # postagem tem hora: passa na frente


class Fila:
    def __init__(self, ao_terminar=None):
        self.trabalhos, self.cond = {}, threading.Condition()
        self.ao_terminar, self.vez = ao_terminar, {}       # vez: quando cada pessoa foi atendida por ultimo
        threading.Thread(target=self._girar, daemon=True, name="fila").start()

    def pedir(self, tipo, historia, args=(), rev=None, dono=None):
        """Entra na fila. Pedido igual ja esperando nao entra de novo; se a historia mudou, o antigo e refeito."""
        with self.cond:
            for t in list(self.trabalhos.values()):
                if (t["tipo"], t["historia"], t["args"]) == (tipo, historia, list(args)) and t["estado"] in ("espera", "fazendo"):
                    if t["estado"] == "espera" or t["rev"] == rev:
                        t["rev"] = rev
                        return self._ver(t)
                    self._parar(t)
            self._esquecer()
            t = {"id": secrets.token_hex(5), "tipo": tipo, "historia": historia, "args": list(args), "rev": rev, "estado": "espera", "dono": dono,
                 "etapa": "Na fila", "parte": 0.0, "pedido": time.time(), "erro": None}
            self.trabalhos[t["id"]] = t
            self.cond.notify_all()
            return self._ver(t)

    def ver(self, historia=None):
        with self.cond:
            return [self._ver(t) for t in self.trabalhos.values() if historia in (None, t["historia"])]

    def cancelar_um(self, tipo, historia, args):
        with self.cond:
            alvo = [t["id"] for t in self.trabalhos.values() if (t["tipo"], t["historia"], t["args"]) == (tipo, historia, list(args))]
        for tid in alvo:
            self.cancelar(tid)

    def historia_de(self, tid):
        with self.cond:
            return (self.trabalhos.get(tid) or {}).get("historia")

    def cancelar(self, tid=None, historia=None):
        with self.cond:
            for t in list(self.trabalhos.values()):
                if t["id"] == tid or (historia and t["historia"] == historia):
                    if t["estado"] in ("espera", "fazendo"):
                        self._parar(t)
                    if historia:
                        self.trabalhos.pop(t["id"], None)
            self.cond.notify_all()

    def _ver(self, t):
        v = {k: v for k, v in t.items() if k not in ("proc", "dono")}
        if t["estado"] == "espera" and any(o["estado"] == "fazendo" and o["dono"] != t["dono"] for o in self.trabalhos.values()):
            v["etapa"] = "Esperando o vídeo de outra pessoa"
        return v

    @staticmethod
    def _parar(t):
        antes, t["estado"] = t["estado"], "cancelado"
        if antes == "fazendo" and t.get("proc"):
            matar(t["proc"])

    def _esquecer(self):
        prontos = [t for t in self.trabalhos.values() if t["estado"] not in ("espera", "fazendo")]
        for t in sorted(prontos, key=lambda t: t["pedido"])[:-30]:
            del self.trabalhos[t["id"]]

    def _girar(self):
        while True:
            with self.cond:
                while not (espera := [t for t in self.trabalhos.values() if t["estado"] == "espera"]):
                    self.cond.wait()
                t = min(espera, key=lambda t: (PRIORIDADE.get(t["tipo"], 1), self.vez.get(t["dono"], 0), t["pedido"]))   # reveza as pessoas
                self.vez[t["dono"]] = time.time()
                t.update(estado="fazendo", etapa="Começando", comecou=time.time())
                try:
                    t["proc"] = subprocess.Popen([sys.executable, "-m", "crecrole.trabalho", t["tipo"], t["historia"], *t["args"]],
                                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, start_new_session=True)
                except OSError as e:
                    t.update(estado="erro", erro=f"Não consegui começar o trabalho: {e}")
                    continue
            try:                                       # nada que aconteca com um trabalho pode parar a fila
                self._acompanhar(t)
                if self.ao_terminar:
                    self.ao_terminar(self._ver(t))
            except Exception:                          # noqa: BLE001 - disco cheio, por exemplo
                traceback.print_exc()
                with self.cond:
                    if t["estado"] == "fazendo":
                        t.pop("proc", None)
                        t.update(estado="erro", erro="Algo inesperado parou o trabalho. Tente de novo.")

    def _acompanhar(self, t):
        fim = None
        for linha in t["proc"].stdout:
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            with self.cond:
                if "etapa" in d:
                    t["etapa"] = d["etapa"]
                    t["parte"] = round(d["feito"] / d["total"], 3) if d.get("total") else 0.0
                elif "pronto" in d or "erro" in d:
                    fim = d
        codigo = t["proc"].wait()
        with self.cond:
            t.pop("proc")
            if t["estado"] == "cancelado":
                return
            if fim and "pronto" in fim:
                t.update(estado="pronto", etapa="Pronto", parte=1.0)
            else:
                t.update(estado="erro", erro=(fim or {}).get("erro") or (
                    "Faltou memória no servidor e o trabalho foi encerrado. Tente de novo com menos coisa rodando." if codigo == -9
                    else f"O trabalho parou sem aviso (código {codigo})."))


def matar(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass

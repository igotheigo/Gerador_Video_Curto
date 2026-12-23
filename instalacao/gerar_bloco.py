"""Prepara a entrega.

    python instalacao/gerar_bloco.py manifesto       antes do commit: refaz o MANIFESTO (sha256 do que vai para a VM)
    python instalacao/gerar_bloco.py bloco <commit>  depois do commit: gera crecrole-bloco.txt preso a esse commit
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
AQUI = RAIZ / "instalacao"


def arquivos():
    fixos = ["Dockerfile", ".dockerignore", "requirements.txt", "instalacao/homer.py"]
    return sorted(fixos + [str(p.relative_to(RAIZ)) for p in (RAIZ / "crecrole").rglob("*") if p.is_file() and "__pycache__" not in p.parts])


def manifesto():
    return "".join(f"{hashlib.sha256((RAIZ / f).read_bytes()).hexdigest()}  {f}\n" for f in arquivos())


def bloco(rev):
    if not re.fullmatch(r"[0-9a-f]{40}", rev):
        rev = subprocess.run(["git", "rev-parse", rev], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.strip()
    no_commit = subprocess.run(["git", "show", f"{rev}:MANIFESTO"], cwd=RAIZ, capture_output=True, check=True).stdout
    corpo = "\n".join(x for x in (AQUI / "instalar.sh").read_text().splitlines() if not x.startswith("# shellcheck"))
    corpo = corpo.replace("@REV@", rev).replace("@RESUMO@", hashlib.sha256(no_commit).hexdigest()).rstrip("\n")
    b = f"# Crecrole - instala ou atualiza o gerador de videos na VM. Cole tudo e de Enter.\nbash <<'INSTALAR'\n{corpo}\nINSTALAR\n"
    erros = [diz for ruim, diz in ((any(ord(c) > 126 or (ord(c) < 32 and c != "\n") for c in b), "caractere fora do ASCII, TAB ou CR"),
                                   ("!" in b, "tem !"), (max(map(len, b.split("\n"))) > 200, "linha com mais de 200 colunas"),
                                   (len(b) >= 25000, "maior que 25.000 bytes"), (b.count("\nINSTALAR\n") != 1, "marcador repetido"),
                                   ("@RE" in b, "faltou preencher")) if ruim]
    if erros:
        sys.exit("RECUSADO: " + "; ".join(erros))
    return b


if __name__ == "__main__":
    if sys.argv[1] == "manifesto":
        (RAIZ / "MANIFESTO").write_text(manifesto())
        print(len(arquivos()), "arquivos")
    else:
        b = bloco(sys.argv[2])
        (AQUI / "crecrole-bloco.txt").write_text(b)
        print(len(b), "bytes,", b.count("\n"), "linhas")

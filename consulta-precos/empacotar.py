"""Gera publicar/consulta-precos.zip para enviar ao servidor (PythonAnywhere).

Inclui o código e uma cópia consistente do banco atual (produtos e histórico).
NÃO inclui: ambiente virtual, backups, chave secreta, certificados nem o código
de configuração — esses são gerados no próprio servidor.

    .venv\\Scripts\\python.exe empacotar.py
"""
import os
import sqlite3
import tempfile
import zipfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
INCLUIR = ["app.py", "config.py", "database.py", "wsgi.py", "gerenciar.py", "requirements.txt",
           "README.md", "PUBLICAR.md", "routes", "services", "templates", "static"]


def main():
    destino_dir = os.path.join(RAIZ, "publicar")
    os.makedirs(destino_dir, exist_ok=True)
    destino = os.path.join(destino_dir, "consulta-precos.zip")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for item in INCLUIR:
            caminho = os.path.join(RAIZ, item)
            if os.path.isfile(caminho):
                z.write(caminho, item)
                continue
            for pasta, subpastas, arquivos in os.walk(caminho):
                subpastas[:] = [s for s in subpastas if s != "__pycache__"]
                for a in arquivos:
                    completo = os.path.join(pasta, a)
                    z.write(completo, os.path.relpath(completo, RAIZ).replace(os.sep, "/"))
        for vazio in ("backups/.gitkeep", "uploads/.gitkeep"):
            z.writestr(vazio, "")
        banco = os.path.join(RAIZ, "data", "precos.db")
        if os.path.exists(banco):
            tmp = os.path.join(tempfile.mkdtemp(), "precos.db")
            origem, copia = sqlite3.connect(banco), sqlite3.connect(tmp)
            origem.backup(copia)  # cópia consistente mesmo com o sistema aberto
            copia.execute("PRAGMA journal_mode = DELETE")
            n = copia.execute("SELECT COUNT(*) FROM produtos").fetchone()[0]
            copia.close()
            origem.close()
            z.write(tmp, "data/precos.db")
            print(f"Banco incluído: {n} produtos.")
    print("Pacote gerado:", destino, f"({os.path.getsize(destino) // 1024} KB)")


if __name__ == "__main__":
    main()

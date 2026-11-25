"""Ferramenta de linha de comando para administração.

    python gerenciar.py usuarios                  -> lista os usuários
    python gerenciar.py criar-admin NOME          -> cria um administrador (pede a senha)
    python gerenciar.py criar-admin-provisorio [NOME] -> admin com senha provisória (data/senha_inicial.txt)
    python gerenciar.py redefinir-senha NOME      -> define nova senha (ex.: esqueceu a senha)
    python gerenciar.py codigo                    -> mostra o código de primeira configuração
    python gerenciar.py backup                    -> cria um backup manual agora
    python gerenciar.py backup-auto               -> backup automático, se estiver no horário
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database  # noqa: E402
from config import Config  # noqa: E402
from services import backup, usuarios  # noqa: E402
from services.validacao import ErroValidacao  # noqa: E402


def _senha():
    s1 = getpass.getpass("Nova senha: ")
    s2 = getpass.getpass("Repita a senha: ")
    if s1 != s2:
        sys.exit("As senhas não conferem.")
    return s1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("comando", choices=["usuarios", "criar-admin", "criar-admin-provisorio", "redefinir-senha",
                                       "codigo", "backup", "backup-auto"])
    p.add_argument("nome", nargs="?")
    a = p.parse_args()
    database.init_db(Config.DATABASE)
    conn = database.connect(Config.DATABASE)
    try:
        if a.comando == "usuarios":
            for u in usuarios.listar(conn):
                print(f"{u['id']:>3}  {u['nome']:<25} {u['papel_descricao']:<15} {'ativo' if u['ativo'] else 'inativo'}")
        elif a.comando == "criar-admin":
            if not a.nome:
                sys.exit("Informe o nome: python gerenciar.py criar-admin NOME")
            u = usuarios.criar(conn, a.nome, _senha(), "admin")
            usuarios.apagar_codigo(Config.DATA_DIR)
            print(f"Administrador '{u['nome']}' criado.")
        elif a.comando == "criar-admin-provisorio":
            u, _ = usuarios.criar_admin_provisorio(conn, Config.DATA_DIR, a.nome or "admin")
            print(f"Administrador '{u['nome']}' criado com senha provisória.")
            print("A senha está em:", usuarios.arquivo_senha_inicial(Config.DATA_DIR))
        elif a.comando == "redefinir-senha":
            row = conn.execute("SELECT id FROM usuarios WHERE nome = ? COLLATE NOCASE", (a.nome or "",)).fetchone()
            if not row:
                sys.exit("Usuário não encontrado.")
            usuarios.atualizar(conn, row["id"], senha=_senha(), ativo=True)
            print("Senha redefinida e usuário ativado.")
        elif a.comando == "codigo":
            if usuarios.existe_algum(conn):
                print("O sistema já tem usuários. Use 'criar-admin' ou 'redefinir-senha'.")
            else:
                print("Código de configuração:", usuarios.codigo_configuracao(Config.DATA_DIR))
        elif a.comando == "backup":
            b = backup.criar_backup(Config.DATABASE, Config.BACKUP_DIR, "manual")
            print("Backup criado:", b["arquivo"], b["resumo"])
        elif a.comando == "backup-auto":  # para tarefa agendada (respeita frequência e retenção)
            b = backup.executar_se_necessario(Config.DATABASE, Config.BACKUP_DIR)
            print("Backup automático criado:", b["arquivo"] if b else "não era necessário agora")
    except ErroValidacao as e:
        sys.exit(e.mensagem)
    finally:
        conn.close()


if __name__ == "__main__":
    main()

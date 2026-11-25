"""Usuários, senhas e permissões.

Papéis:
- admin:       tudo (inclui excluir produtos, importar planilhas, backup e usuários)
- funcionario: consultar, cadastrar, editar e alterar preços, ver histórico
"""
import os
import secrets
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash

from database import agora, transaction
from services.validacao import ErroValidacao, texto_opcional

PAPEIS = {"admin": "Administrador", "funcionario": "Funcionário"}
SENHA_MINIMA = 6

# --------------------------------------------------------------- tentativas de login
_falhas = {}
_falhas_lock = threading.Lock()
MAX_FALHAS = 5
BLOQUEIO_SEGUNDOS = 5 * 60


def _chave(nome, ip):
    return f"{(nome or '').lower()}|{ip}"


def bloqueado(nome, ip):
    with _falhas_lock:
        n, ate = _falhas.get(_chave(nome, ip), (0, 0))
        return ate > time.time()


def registrar_falha(nome, ip):
    with _falhas_lock:
        k = _chave(nome, ip)
        n, ate = _falhas.get(k, (0, 0))
        n += 1
        _falhas[k] = (n, time.time() + BLOQUEIO_SEGUNDOS if n >= MAX_FALHAS else 0)


def limpar_falhas(nome, ip):
    with _falhas_lock:
        _falhas.pop(_chave(nome, ip), None)


# --------------------------------------------------------------- validação
def _validar_nome(nome):
    nome = texto_opcional(nome, 40)
    if not nome or len(nome) < 2:
        raise ErroValidacao("Informe o nome de usuário (mínimo 2 letras).", "nome")
    return nome


def _validar_senha(senha):
    senha = senha or ""
    if len(senha) < SENHA_MINIMA:
        raise ErroValidacao(f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres.", "senha")
    if len(senha) > 200:
        raise ErroValidacao("Senha muito longa.", "senha")
    return senha


def _publico(row):
    if row is None:
        return None
    return {"id": row["id"], "nome": row["nome"], "papel": row["papel"],
            "papel_descricao": PAPEIS[row["papel"]], "ativo": bool(row["ativo"]),
            "criado_em": row["criado_em"], "ultimo_acesso": row["ultimo_acesso"],
            "trocar_senha": bool(row["trocar_senha"])}


# --------------------------------------------------------------- operações
def existe_algum(conn):
    return conn.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone() is not None


def buscar(conn, usuario_id):
    row = conn.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    return _publico(row)


def listar(conn):
    rows = conn.execute("SELECT * FROM usuarios ORDER BY ativo DESC, nome COLLATE NOCASE").fetchall()
    return [_publico(r) for r in rows]


def criar(conn, nome, senha, papel="funcionario", trocar_senha=False):
    """``trocar_senha``: obriga o usuário a definir a própria senha no primeiro login."""
    nome = _validar_nome(nome)
    senha = _validar_senha(senha)
    if papel not in PAPEIS:
        raise ErroValidacao("Tipo de usuário inválido.", "papel")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM usuarios WHERE nome = ? COLLATE NOCASE", (nome,)).fetchone():
            raise ErroValidacao("Já existe um usuário com esse nome.", "nome")
        cur = conn.execute(
            "INSERT INTO usuarios (nome, senha_hash, papel, ativo, criado_em, trocar_senha) VALUES (?, ?, ?, 1, ?, ?)",
            (nome, generate_password_hash(senha), papel, agora(), int(bool(trocar_senha))),
        )
    return buscar(conn, cur.lastrowid)


def gerar_senha_provisoria():
    alfabeto = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem caracteres ambíguos
    return "".join(secrets.choice(alfabeto) for _ in range(12))


def criar_admin_provisorio(conn, data_dir, nome="admin"):
    """Cria o administrador com senha provisória (troca obrigatória no 1º login).
    A senha é gravada em data/senha_inicial.txt, que é apagado quando ela for trocada."""
    senha = gerar_senha_provisoria()
    usuario = criar(conn, nome, senha, "admin", trocar_senha=True)
    with open(arquivo_senha_inicial(data_dir), "w", encoding="utf-8") as f:
        f.write(f"Usuário: {usuario['nome']}\nSenha provisória: {senha}\n"
                "No primeiro login o sistema pedirá uma nova senha; depois disso este arquivo é apagado.\n")
    apagar_codigo(data_dir)
    return usuario, senha


def arquivo_senha_inicial(data_dir):
    return os.path.join(data_dir, "senha_inicial.txt")


def autenticar(conn, nome, senha):
    row = conn.execute("SELECT * FROM usuarios WHERE nome = ? COLLATE NOCASE", ((nome or "").strip(),)).fetchone()
    if row is None or not row["ativo"] or not check_password_hash(row["senha_hash"], senha or ""):
        return None
    conn.execute("UPDATE usuarios SET ultimo_acesso = ? WHERE id = ?", (agora(), row["id"]))
    return _publico(row)


def _admins_ativos(conn, exceto_id=None):
    sql = "SELECT COUNT(*) FROM usuarios WHERE papel = 'admin' AND ativo = 1"
    params = []
    if exceto_id is not None:
        sql += " AND id <> ?"
        params.append(exceto_id)
    return conn.execute(sql, params).fetchone()[0]


def atualizar(conn, usuario_id, papel=None, ativo=None, senha=None):
    with transaction(conn):
        atual = buscar(conn, usuario_id)
        if atual is None:
            raise ErroValidacao("Usuário não encontrado.")
        novo_papel = papel if papel is not None else atual["papel"]
        novo_ativo = bool(ativo) if ativo is not None else atual["ativo"]
        if novo_papel not in PAPEIS:
            raise ErroValidacao("Tipo de usuário inválido.")
        if atual["papel"] == "admin" and atual["ativo"] and (novo_papel != "admin" or not novo_ativo):
            if _admins_ativos(conn, exceto_id=usuario_id) == 0:
                raise ErroValidacao("É preciso manter pelo menos um administrador ativo.")
        conn.execute("UPDATE usuarios SET papel = ?, ativo = ? WHERE id = ?",
                     (novo_papel, int(novo_ativo), usuario_id))
        if senha is not None:  # senha definida pelo administrador: provisória
            conn.execute("UPDATE usuarios SET senha_hash = ?, trocar_senha = 1 WHERE id = ?",
                         (generate_password_hash(_validar_senha(senha)), usuario_id))
    return buscar(conn, usuario_id)


def trocar_propria_senha(conn, usuario_id, senha_atual, senha_nova):
    row = conn.execute("SELECT senha_hash FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    if row is None or not check_password_hash(row["senha_hash"], senha_atual or ""):
        raise ErroValidacao("A senha atual está incorreta.", "senha_atual")
    if senha_nova == senha_atual:
        raise ErroValidacao("A nova senha precisa ser diferente da atual.", "senha_nova")
    conn.execute("UPDATE usuarios SET senha_hash = ?, trocar_senha = 0 WHERE id = ?",
                 (generate_password_hash(_validar_senha(senha_nova)), usuario_id))


# --------------------------------------------------------------- primeira configuração
def arquivo_codigo(data_dir):
    return os.path.join(data_dir, "codigo_configuracao.txt")


def codigo_configuracao(data_dir):
    """Código exigido para criar o primeiro administrador.

    Fica num arquivo da pasta de dados: só quem tem acesso ao computador/servidor
    consegue lê-lo — assim um estranho não pode "tomar posse" do sistema online.
    """
    caminho = arquivo_codigo(data_dir)
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            codigo = f.read().strip()
        if codigo:
            return codigo
    codigo = "-".join(secrets.token_hex(2).upper() for _ in range(3))
    os.makedirs(data_dir, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(codigo + "\n")
    return codigo


def apagar_codigo(data_dir):
    try:
        os.remove(arquivo_codigo(data_dir))
    except OSError:
        pass

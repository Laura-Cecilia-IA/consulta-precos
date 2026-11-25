"""Camada de acesso ao banco de dados SQLite.

- Uma conexão por requisição (armazenada em ``flask.g``).
- Chaves estrangeiras ativadas e modo WAL para leituras concorrentes.
- Preços sempre armazenados em CENTAVOS (inteiros) para evitar erros de
  arredondamento de ponto flutuante.
"""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from flask import current_app, g

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS categorias (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    criado_em   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS marcas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    criado_em   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS produtos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nome            TEXT NOT NULL,
    codigo_barras   TEXT NOT NULL UNIQUE,
    preco_centavos  INTEGER NOT NULL CHECK (preco_centavos > 0),
    categoria_id    INTEGER REFERENCES categorias(id) ON DELETE SET NULL,
    marca_id        INTEGER REFERENCES marcas(id) ON DELETE SET NULL,
    descricao       TEXT,
    criado_em       TEXT NOT NULL,
    atualizado_em   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_produtos_nome ON produtos(nome COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_produtos_categoria ON produtos(categoria_id);
CREATE INDEX IF NOT EXISTS idx_produtos_criado ON produtos(criado_em);

-- Histórico permanente: guarda nome e código como "foto" do momento,
-- assim continua legível mesmo se o produto for excluído depois.
CREATE TABLE IF NOT EXISTS historico_precos (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    produto_id              INTEGER REFERENCES produtos(id) ON DELETE SET NULL,
    nome_produto            TEXT NOT NULL,
    codigo_barras           TEXT NOT NULL,
    preco_anterior_centavos INTEGER,
    preco_novo_centavos     INTEGER NOT NULL,
    origem                  TEXT NOT NULL CHECK (origem IN ('cadastro','alteracao','importacao')),
    usuario                 TEXT,
    criado_em               TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_hist_produto ON historico_precos(produto_id);
CREATE INDEX IF NOT EXISTS idx_hist_codigo ON historico_precos(codigo_barras);
CREATE INDEX IF NOT EXISTS idx_hist_data ON historico_precos(criado_em);

-- O histórico nunca pode ser alterado ou apagado pela aplicação.
CREATE TRIGGER IF NOT EXISTS trg_hist_sem_update
BEFORE UPDATE OF nome_produto, codigo_barras, preco_anterior_centavos,
                 preco_novo_centavos, origem, usuario, criado_em ON historico_precos
BEGIN
    SELECT RAISE(ABORT, 'O histórico de preços não pode ser alterado');
END;
CREATE TRIGGER IF NOT EXISTS trg_hist_sem_delete
BEFORE DELETE ON historico_precos
BEGIN
    SELECT RAISE(ABORT, 'O histórico de preços não pode ser apagado');
END;

CREATE TABLE IF NOT EXISTS consultas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    termo           TEXT NOT NULL,
    por_codigo      INTEGER NOT NULL DEFAULT 0,
    encontrado      INTEGER NOT NULL,
    produto_id      INTEGER REFERENCES produtos(id) ON DELETE SET NULL,
    criado_em       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_consultas_data ON consultas(criado_em);
CREATE INDEX IF NOT EXISTS idx_consultas_termo ON consultas(termo);

CREATE TABLE IF NOT EXISTS importacoes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    arquivo         TEXT NOT NULL,
    inseridos       INTEGER NOT NULL DEFAULT 0,
    atualizados     INTEGER NOT NULL DEFAULT 0,
    ignorados       INTEGER NOT NULL DEFAULT 0,
    erros           INTEGER NOT NULL DEFAULT 0,
    erros_detalhe   TEXT,
    usuario         TEXT,
    criado_em       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usuarios (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    senha_hash  TEXT NOT NULL,
    papel       TEXT NOT NULL CHECK (papel IN ('admin','funcionario')),
    ativo       INTEGER NOT NULL DEFAULT 1,
    criado_em   TEXT NOT NULL,
    ultimo_acesso TEXT,
    trocar_senha INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS configuracoes (
    chave   TEXT PRIMARY KEY,
    valor   TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "backup_auto_ativo": "1",
    "backup_frequencia_horas": "24",
    "backup_manter_copias": "10",
}

REQUIRED_TABLES = {"produtos", "historico_precos", "categorias", "marcas", "consultas"}


def agora() -> str:
    """Data/hora local no formato ISO usado em todo o banco."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)  # autocommit; transações explícitas
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction(conn: sqlite3.Connection, immediate: bool = True):
    """Transação explícita: tudo ou nada."""
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def ensure_schema(conn: sqlite3.Connection):
    """Cria/atualiza as tabelas e configurações padrão (idempotente)."""
    conn.executescript(SCHEMA)
    # migrações de colunas novas em bancos já existentes
    colunas = {r[1] for r in conn.execute("PRAGMA table_info(usuarios)")}
    if "trocar_senha" not in colunas:
        conn.execute("ALTER TABLE usuarios ADD COLUMN trocar_senha INTEGER NOT NULL DEFAULT 0")
    for chave, valor in DEFAULT_SETTINGS.items():
        conn.execute(
            "INSERT OR IGNORE INTO configuracoes (chave, valor) VALUES (?, ?)", (chave, valor)
        )
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def init_db(path: str):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = connect(path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        ensure_schema(conn)
    finally:
        conn.close()


def get_setting(conn, chave, padrao=None):
    row = conn.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,)).fetchone()
    return row["valor"] if row else padrao


def set_setting(conn, chave, valor):
    conn.execute(
        "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        (chave, str(valor)),
    )

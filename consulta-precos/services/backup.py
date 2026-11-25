"""Backup e restauração do banco SQLite.

Usa a API oficial de backup do SQLite (``Connection.backup``), que copia o
banco de forma consistente mesmo com a aplicação em uso — diferente de copiar
o arquivo .db, que pode gerar cópias corrompidas durante uma escrita.
"""
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta

from database import REQUIRED_TABLES, connect, ensure_schema, get_setting, set_setting
from services.validacao import ErroValidacao

PADRAO_NOME = re.compile(r"^backup_(\d{8})_(\d{6})(?:_(\d+))?_(auto|manual|pre-restauracao|enviado)\.db$")
TIPOS = {
    "auto": "Automático",
    "manual": "Manual",
    "pre-restauracao": "Antes de restaurar",
    "enviado": "Arquivo enviado",
}
_lock = threading.RLock()


# --------------------------------------------------------------------------- utilidades
def _nome_novo(backup_dir, tipo):
    base = datetime.now().strftime("backup_%Y%m%d_%H%M%S")
    nome = f"{base}_{tipo}.db"
    n = 1
    while os.path.exists(os.path.join(backup_dir, nome)):  # nunca sobrescreve
        nome = f"{base}_{n}_{tipo}.db"
        n += 1
    return nome


def caminho_seguro(backup_dir, nome):
    """Impede acesso a arquivos fora da pasta de backups (path traversal)."""
    if not nome or not PADRAO_NOME.match(nome):
        raise ErroValidacao("Arquivo de backup inválido.")
    caminho = os.path.join(backup_dir, nome)
    if not os.path.isfile(caminho):
        raise ErroValidacao("Backup não encontrado.")
    return caminho


def verificar_arquivo(caminho):
    """Valida se o arquivo é um banco SQLite íntegro desta aplicação.

    Retorna um resumo (quantidade de produtos e registros de histórico).
    """
    try:
        with open(caminho, "rb") as f:
            cabecalho = f.read(16)
    except OSError:
        raise ErroValidacao("Não foi possível ler o arquivo de backup.")
    if cabecalho != b"SQLite format 3\x00":
        raise ErroValidacao("O arquivo não é um banco de dados SQLite válido (pode estar corrompido).")
    try:
        conn = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
        try:
            resultado = conn.execute("PRAGMA integrity_check").fetchone()[0]
            if resultado != "ok":
                raise ErroValidacao(f"O backup está corrompido (verificação de integridade: {resultado}).")
            tabelas = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            faltando = REQUIRED_TABLES - tabelas
            if faltando:
                raise ErroValidacao("O arquivo não é um backup deste sistema (tabelas ausentes: "
                                    + ", ".join(sorted(faltando)) + ").")
            return {
                "produtos": conn.execute("SELECT COUNT(*) FROM produtos").fetchone()[0],
                "historico": conn.execute("SELECT COUNT(*) FROM historico_precos").fetchone()[0],
                "categorias": conn.execute("SELECT COUNT(*) FROM categorias").fetchone()[0],
            }
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise ErroValidacao(f"O backup está corrompido ou ilegível ({exc}).")


# --------------------------------------------------------------------------- operações
def criar_backup(db_path, backup_dir, tipo="manual"):
    if tipo not in TIPOS:
        raise ValueError("tipo de backup inválido")
    with _lock:
        os.makedirs(backup_dir, exist_ok=True)
        nome = _nome_novo(backup_dir, tipo)
        destino = os.path.join(backup_dir, nome)
        temporario = destino + ".tmp"
        origem = connect(db_path)
        try:
            dest = sqlite3.connect(temporario)
            try:
                origem.backup(dest)  # cópia consistente (API de backup do SQLite)
                dest.execute("PRAGMA journal_mode = DELETE")  # arquivo único, autocontido
            finally:
                dest.close()
        finally:
            origem.close()
        try:
            resumo = verificar_arquivo(temporario)
        except ErroValidacao:
            os.remove(temporario)
            raise
        os.replace(temporario, destino)
        return {**info_backup(backup_dir, nome), "resumo": resumo}


def info_backup(backup_dir, nome):
    m = PADRAO_NOME.match(nome)
    caminho = os.path.join(backup_dir, nome)
    data = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    return {
        "arquivo": nome,
        "tipo": m.group(4),
        "tipo_descricao": TIPOS[m.group(4)],
        "criado_em": data.strftime("%Y-%m-%d %H:%M:%S"),
        "tamanho_bytes": os.path.getsize(caminho),
    }


def listar_backups(backup_dir):
    if not os.path.isdir(backup_dir):
        return []
    itens = [info_backup(backup_dir, n) for n in os.listdir(backup_dir) if PADRAO_NOME.match(n)]
    itens.sort(key=lambda b: (b["criado_em"], b["arquivo"]), reverse=True)
    return itens


def aplicar_retencao(backup_dir, manter):
    """Remove apenas backups AUTOMÁTICOS excedentes. Manuais e de segurança
    (antes de restaurar) nunca são apagados automaticamente."""
    manter = max(1, int(manter))
    automaticos = [b for b in listar_backups(backup_dir) if b["tipo"] == "auto"]
    removidos = []
    for b in automaticos[manter:]:
        try:
            os.remove(os.path.join(backup_dir, b["arquivo"]))
            removidos.append(b["arquivo"])
        except OSError:
            pass
    return removidos


def restaurar(db_path, backup_dir, nome):
    """Restaura um backup existente na pasta de backups.

    Passos: valida o arquivo -> cria cópia de segurança do banco atual ->
    copia o backup para o banco em uso -> confere a integridade final.
    """
    with _lock:
        caminho = caminho_seguro(backup_dir, nome)
        resumo_backup = verificar_arquivo(caminho)
        seguranca = criar_backup(db_path, backup_dir, "pre-restauracao")
        origem = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
        try:
            destino = connect(db_path)
            try:
                origem.backup(destino)  # substitui o conteúdo de forma atômica
                ensure_schema(destino)  # garante tabelas/índices de versões novas
                check = destino.execute("PRAGMA integrity_check").fetchone()[0]
                produtos = destino.execute("SELECT COUNT(*) FROM produtos").fetchone()[0]
                historico = destino.execute("SELECT COUNT(*) FROM historico_precos").fetchone()[0]
            finally:
                destino.close()
        finally:
            origem.close()
        if check != "ok" or produtos != resumo_backup["produtos"] or historico != resumo_backup["historico"]:
            # algo deu errado: volta para a cópia de segurança
            _copiar_para(os.path.join(backup_dir, seguranca["arquivo"]), db_path)
            raise ErroValidacao("A restauração não pôde ser confirmada e foi desfeita. "
                                "O banco voltou ao estado anterior.")
        return {"restaurado": nome, "copia_seguranca": seguranca["arquivo"],
                "produtos": produtos, "historico": historico}


def _copiar_para(origem_path, db_path):
    origem = sqlite3.connect(f"file:{origem_path}?mode=ro", uri=True)
    try:
        destino = connect(db_path)
        try:
            origem.backup(destino)
        finally:
            destino.close()
    finally:
        origem.close()


def salvar_enviado(backup_dir, arquivo_storage):
    """Recebe um backup enviado pelo usuário, valida e guarda na pasta de backups."""
    os.makedirs(backup_dir, exist_ok=True)
    nome = _nome_novo(backup_dir, "enviado")
    destino = os.path.join(backup_dir, nome)
    temporario = destino + ".upload"
    arquivo_storage.save(temporario)
    try:
        verificar_arquivo(temporario)
    except ErroValidacao:
        os.remove(temporario)
        raise
    os.replace(temporario, destino)
    return nome


# --------------------------------------------------------------------------- automático
def configuracao(conn):
    return {
        "ativo": get_setting(conn, "backup_auto_ativo", "1") == "1",
        "frequencia_horas": int(get_setting(conn, "backup_frequencia_horas", "24")),
        "manter_copias": int(get_setting(conn, "backup_manter_copias", "10")),
    }


def salvar_configuracao(conn, ativo, frequencia_horas, manter_copias):
    try:
        frequencia_horas = int(frequencia_horas)
        manter_copias = int(manter_copias)
    except (TypeError, ValueError):
        raise ErroValidacao("Valores de configuração inválidos.")
    if not 1 <= frequencia_horas <= 24 * 30:
        raise ErroValidacao("A frequência deve ser entre 1 hora e 30 dias.")
    if not 1 <= manter_copias <= 365:
        raise ErroValidacao("A quantidade de cópias deve ser entre 1 e 365.")
    set_setting(conn, "backup_auto_ativo", "1" if ativo else "0")
    set_setting(conn, "backup_frequencia_horas", frequencia_horas)
    set_setting(conn, "backup_manter_copias", manter_copias)
    return configuracao(conn)


def ultimo_automatico(backup_dir):
    for b in listar_backups(backup_dir):
        if b["tipo"] == "auto":
            return datetime.strptime(b["criado_em"], "%Y-%m-%d %H:%M:%S")
    return None


def proximo_automatico(conn, backup_dir):
    cfg = configuracao(conn)
    if not cfg["ativo"]:
        return None
    ultimo = ultimo_automatico(backup_dir)
    if ultimo is None:
        return datetime.now()
    return ultimo + timedelta(hours=cfg["frequencia_horas"])


def executar_se_necessario(db_path, backup_dir):
    """Chamado periodicamente pelo agendador. Retorna o backup criado ou None."""
    conn = connect(db_path)
    try:
        cfg = configuracao(conn)
        proximo = proximo_automatico(conn, backup_dir)
    finally:
        conn.close()
    if not cfg["ativo"] or proximo is None or datetime.now() < proximo:
        return None
    b = criar_backup(db_path, backup_dir, "auto")
    aplicar_retencao(backup_dir, cfg["manter_copias"])
    return b


class Agendador(threading.Thread):
    def __init__(self, db_path, backup_dir, intervalo=60, logger=None):
        super().__init__(daemon=True, name="backup-automatico")
        self.db_path, self.backup_dir, self.intervalo, self.logger = db_path, backup_dir, intervalo, logger
        self._parar = threading.Event()

    def run(self):
        time.sleep(5)  # deixa o servidor subir primeiro
        while not self._parar.is_set():
            try:
                b = executar_se_necessario(self.db_path, self.backup_dir)
                if b and self.logger:
                    self.logger.info("Backup automático criado: %s", b["arquivo"])
            except Exception as exc:  # nunca derruba a aplicação
                if self.logger:
                    self.logger.error("Falha no backup automático: %s", exc)
            self._parar.wait(self.intervalo)

    def parar(self):
        self._parar.set()
